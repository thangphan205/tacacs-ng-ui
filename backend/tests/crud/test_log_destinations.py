"""
Log destinations follow TACACS_LOG_DIRECTORY, for the writer and the readers (#465).

tac_plus-ng used to write to the stored ``*_logfile_destination`` values while
statistics, alerts, SIEM and the TACACS Logs page read under
TACACS_LOG_DIRECTORY. A custom directory, or an edited destination, sent them
to different places and every reader silently found nothing.
"""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlmodel import Session, select

from app.core.config import Settings, check_log_directory, settings
from app.core.log_paths import DESTINATION_FIELDS, log_destinations
from app.crud.tacacs_configs import generate_tacacs_ng_config
from app.mcp_server.service import get_tacacs_settings
from app.models import TacacsNgSetting, TacacsNgSettingUpdate

URL = f"{settings.API_V1_STR}/tacacs_ng_settings/"
CUSTOM = {field: f"/tmp/elsewhere/{t}.log" for field, t in DESTINATION_FIELDS.items()}


@pytest.fixture()
def setting_row(db: Session) -> Generator[TacacsNgSetting, None, None]:
    row = db.exec(select(TacacsNgSetting)).first()
    assert row is not None
    saved = {field: getattr(row, field) for field in DESTINATION_FIELDS}
    yield row
    db.refresh(row)
    for field, value in saved.items():
        setattr(row, field, value)
    db.add(row)
    db.commit()


def _store_custom(db: Session, row: TacacsNgSetting) -> None:
    """A row saved before #465, with destinations the readers never look at."""
    for field, value in CUSTOM.items():
        setattr(row, field, value)
    db.add(row)
    db.commit()


@pytest.mark.parametrize("directory", ["/var/log/tacacs", "/var/log/tacacs/"])
def test_destinations_follow_the_directory(
    directory: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "TACACS_LOG_DIRECTORY", directory)
    assert log_destinations() == {
        "access_logfile_destination": "/var/log/tacacs/%Y/%m/access-%Y-%m-%d.log",
        "authentication_logfile_destination": (
            "/var/log/tacacs/%Y/%m/authentication-%Y-%m-%d.log"
        ),
        "authorization_logfile_destination": (
            "/var/log/tacacs/%Y/%m/authorization-%Y-%m-%d.log"
        ),
        "accounting_logfile_destination": (
            "/var/log/tacacs/%Y/%m/accounting-%Y-%m-%d.log"
        ),
    }


def test_generated_config_writes_where_the_readers_look(
    db: Session, setting_row: TacacsNgSetting, monkeypatch: pytest.MonkeyPatch
) -> None:
    _store_custom(db, setting_row)
    monkeypatch.setattr(settings, "TACACS_LOG_DIRECTORY", "/data/tacacs/")
    config = generate_tacacs_ng_config(session=db)
    assert "/tmp/elsewhere" not in config
    for log_type in DESTINATION_FIELDS.values():
        assert f"destination = /data/tacacs/%Y/%m/{log_type}-%Y-%m-%d.log" in config, (
            log_type
        )


def test_api_and_mcp_report_the_derived_destinations(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
    setting_row: TacacsNgSetting,
) -> None:
    _store_custom(db, setting_row)
    r = client.get(URL, headers=superuser_token_headers)
    assert r.status_code == 200, r.text
    body = r.json()
    assert {f: body[f] for f in DESTINATION_FIELDS} == log_destinations()
    mcp = get_tacacs_settings(session=db)
    assert {f: mcp[f] for f in DESTINATION_FIELDS} == log_destinations()


def test_api_refuses_another_destination(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.put(
        URL,
        headers=superuser_token_headers,
        json={"accounting_logfile_destination": "/tmp/elsewhere/acct.log"},
    )
    assert r.status_code == 422, r.text
    assert "TACACS_LOG_DIRECTORY" in r.text


def test_saving_brings_a_stored_row_into_line(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    db: Session,
    setting_row: TacacsNgSetting,
) -> None:
    _store_custom(db, setting_row)
    # The settings form resends what GET gave it: the derived values.
    r = client.put(
        URL,
        headers=superuser_token_headers,
        json={"instances_min": setting_row.instances_min, **log_destinations()},
    )
    assert r.status_code == 200, r.text
    db.refresh(setting_row)
    assert {f: getattr(setting_row, f) for f in DESTINATION_FIELDS} == (
        log_destinations()
    )


def test_update_model_accepts_only_the_derived_value() -> None:
    TacacsNgSettingUpdate(**log_destinations())
    with pytest.raises(ValidationError):
        TacacsNgSettingUpdate(access_logfile_destination="/var/log/tacacs/x.log")


@pytest.mark.parametrize("value", ["/var/log/tacacs", "/var/log/tacacs/", "/data"])
def test_valid_log_directories(value: str) -> None:
    assert check_log_directory(value) == value


# Each would split the writer from the readers again, or break the config:
# the directory goes unquoted into the config and tac_plus-ng runs it through
# strftime while the readers do not.
@pytest.mark.parametrize(
    "value",
    [
        "var/log/tacacs",
        "/var/log/%Y",
        "/var/log/tac acs",
        "/var/log/tacacs }",
        '/var/log/"tacacs"',
        "/var/log/#tacacs",
        "/var/log/tacacs\n",
    ],
)
def test_invalid_log_directories(value: str) -> None:
    with pytest.raises(ValueError):
        check_log_directory(value)


def test_settings_refuse_an_invalid_directory(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TACACS_LOG_DIRECTORY", "/var/log/%Y")
    with pytest.raises(ValidationError):
        Settings()
