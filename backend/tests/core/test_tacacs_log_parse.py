"""
Lines with an empty port or a missing / non-IP client must be parsed (#400).

tac_plus-ng writes ``${TIMESTAMP} ${nas}<TAB>${user}<TAB>${port}<TAB>${nac}<TAB>…``
and leaves ``port`` and ``nac`` empty, or puts free text in ``nac``, depending
on the device and the session. The old regexes required a non-empty port and
an IP-shaped client, and dropped most lines from some devices from the Events
tab, the SIEM fields and the authorization / accounting statistics.

The sample lines are the anonymized ones from the issue.
"""

from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from app.core.config import settings
from app.core.tacacs_log_parse import (
    authentication_outcome,
    parse_log_line,
    split_log_line,
)
from app.crud import aaa_statistics, alert_evaluator
from app.crud.tacacs_siem import format_tacacs_syslog
from scripts._log_stats_base import (
    build_log_file_path,
    parse_accounting_logs,
    parse_authentication_logs,
    parse_authorization_logs,
)

DAY = date(2026, 11, 8)
TS = "2026-11-08 08:00:00 +0700"


def _line(*columns: str) -> str:
    return f"{TS} " + "\t".join(columns) + "\n"


# --- authentication -----------------------------------------------------------

AUTH_EMPTY_PORT = _line(
    "192.0.2.10", "collector", "", "198.51.100.4", "shell login succeeded"
)
AUTH_NON_IP_CLIENT = _line(
    "172.19.0.1", "probe", "python_tty0", "python_device", "shell login succeeded"
)
AUTH_NO_CLIENT = _line(
    "192.0.2.20", "alice", "mgmt", "", "pap login failed [Invalid credentials.]"
)

# --- authorization ------------------------------------------------------------

AUTHZ_EMPTY_PORT = _line(
    "192.0.2.10",
    "collector",
    "",
    "198.51.100.4",
    "ro_profile",
    "permit",
    "junos-exec",
    "",
)
AUTHZ_NO_CLIENT = _line(
    "192.0.2.20", "alice", "mgmt", "", "super_profile", "permit", "shell", ""
)
# A profile name must not decide the result: the result column does.
AUTHZ_DENY_WITH_PERMIT_PROFILE = _line(
    "192.0.2.20", "alice", "mgmt", "", "permit_all", "deny", "shell", "show run"
)

# --- accounting ---------------------------------------------------------------

ACCT_NO_CLIENT = _line(
    "192.0.2.30", "collector", "non-tty", "", "start", "shell", "login"
)
ACCT_LOCALHOST = _line(
    "192.0.2.31", "collector", "non-tty", "localhost", "start", "shell", "login"
)
ACCT_UNKNOWN_HOST = _line(
    "192.0.2.32",
    "collector",
    "non-tty",
    "Unknown host - non-tty",
    "stop",
    "shell",
    "request-end-session<cr>",
)
ACCT_CONSOLE = _line("192.0.2.33", "root", "unknown", "console", "start", "shell", "")


@pytest.mark.parametrize(
    ("log_type", "line", "port", "client", "result"),
    [
        ("authentication", AUTH_EMPTY_PORT, None, "198.51.100.4", "success"),
        (
            "authentication",
            AUTH_NON_IP_CLIENT,
            "python_tty0",
            "python_device",
            "success",
        ),
        ("authentication", AUTH_NO_CLIENT, "mgmt", None, "failed"),
        ("authorization", AUTHZ_EMPTY_PORT, None, "198.51.100.4", "permit"),
        ("authorization", AUTHZ_NO_CLIENT, "mgmt", None, "permit"),
        ("authorization", AUTHZ_DENY_WITH_PERMIT_PROFILE, "mgmt", None, "deny"),
        ("accounting", ACCT_NO_CLIENT, "non-tty", None, "start"),
        ("accounting", ACCT_LOCALHOST, "non-tty", "localhost", "start"),
        ("accounting", ACCT_UNKNOWN_HOST, "non-tty", "Unknown host - non-tty", "stop"),
        ("accounting", ACCT_CONSOLE, "unknown", "console", "start"),
    ],
)
def test_events_keep_lines_with_empty_or_non_ip_columns(
    log_type: str, line: str, port: str | None, client: str | None, result: str
) -> None:
    event = parse_log_line(log_type, line)
    assert event is not None, line
    assert event.timestamp == TS
    assert event.port == port
    assert event.client_ip == client
    assert event.result == result


def test_columns_are_read_by_position() -> None:
    fields = split_log_line(AUTH_NON_IP_CLIENT)
    assert fields is not None
    assert fields.nas_ip == "172.19.0.1"
    assert fields.username == "probe"
    # the client column is not folded into the message any more
    assert fields.message == "shell login succeeded"

    # An authorization line with no profile starts its message with a TAB;
    # the result column must still be the second one.
    line = _line("10.0.0.1", "bob", "", "", "", "deny", "shell", "show run")
    event = parse_log_line("authorization", line)
    assert event is not None
    assert event.result == "deny"
    assert event.command == "show run"


def test_usernames_are_not_limited_to_word_characters() -> None:
    for user in ("alice@example.com", "CORP\\alice"):
        event = parse_log_line(
            "authentication",
            _line("10.0.0.1", user, "tty0", "", "shell login succeeded"),
        )
        assert event is not None and event.username == user


@pytest.mark.parametrize(
    "line",
    [
        "",
        "not a log line\n",
        "2026-11-08 08:00:00\t10.0.0.1\talice\ttty0\t192.0.2.7\tshell login succeeded\n",
        _line("10.0.0.1", "alice", "tty0", "192.0.2.7"),  # no message column
        _line("", "alice", "tty0", "192.0.2.7", "shell login succeeded"),  # no NAS
    ],
)
def test_lines_in_another_shape_are_still_rejected(line: str) -> None:
    assert split_log_line(line) is None
    assert parse_log_line("authentication", line) is None


def test_source_ip_falls_back_to_the_nas_for_a_non_ip_client() -> None:
    def source(line: str) -> str:
        fields = split_log_line(line)
        assert fields is not None
        return fields.source_ip

    assert source(AUTH_EMPTY_PORT) == "198.51.100.4"
    assert source(AUTH_NON_IP_CLIENT) == "172.19.0.1"
    assert source(AUTH_NO_CLIENT) == "192.0.2.20"
    assert source(ACCT_LOCALHOST) == "192.0.2.31"
    v6 = _line("10.0.0.1", "alice", "tty0", "2001:db8::7", "shell login succeeded")
    assert source(v6) == "2001:db8::7"


def test_siem_ships_structured_fields_for_a_line_without_client() -> None:
    event = parse_log_line("authentication", AUTH_NO_CLIENT)
    msg = format_tacacs_syslog("authentication", event, AUTH_NO_CLIENT)
    assert (
        "username=alice nas_ip=192.0.2.20 port=mgmt client_ip=- result=failed "
        "msg=pap login failed [Invalid credentials.]"
    ) in msg


# --- statistics -----------------------------------------------------------------


def _write(tmp_path: Path, log_type: str, *lines: str) -> str:
    log_dir = f"{tmp_path}/"
    path = Path(build_log_file_path(DAY, log_type, log_dir))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(lines))
    return log_dir


def test_authentication_statistics_attribute_lines_to_the_right_source(
    tmp_path: Path,
) -> None:
    log_dir = _write(
        tmp_path, "authentication", AUTH_EMPTY_PORT, AUTH_NON_IP_CLIENT, AUTH_NO_CLIENT
    )
    ok, failed = parse_authentication_logs(DAY, log_dir)
    assert ok == {
        ("collector", "192.0.2.10", "198.51.100.4"): 1,
        ("probe", "172.19.0.1", "172.19.0.1"): 1,
    }
    assert failed == {("alice", "192.0.2.20", "192.0.2.20"): 1}


@pytest.mark.parametrize("log_dir", ["/var/log/tacacs", "/var/log/tacacs/"])
def test_build_log_file_path_ignores_trailing_slash(log_dir: str) -> None:
    # #463: without a trailing slash the year was glued onto the directory.
    assert (
        build_log_file_path(DAY, "authentication", log_dir)
        == "/var/log/tacacs/2026/11/authentication-2026-11-08.log"
    )


def test_build_log_file_path_keeps_percent_in_directory() -> None:
    assert (
        build_log_file_path(DAY, "accounting", "/logs/%Y")
        == "/logs/%Y/2026/11/accounting-2026-11-08.log"
    )


def test_statistics_read_a_directory_without_trailing_slash(tmp_path: Path) -> None:
    _write(tmp_path, "authentication", AUTH_EMPTY_PORT)
    ok, _failed = parse_authentication_logs(DAY, str(tmp_path))
    assert ok == {("collector", "192.0.2.10", "198.51.100.4"): 1}


def test_authorization_statistics_count_every_line(tmp_path: Path) -> None:
    log_dir = _write(
        tmp_path,
        "authorization",
        AUTHZ_EMPTY_PORT,
        AUTHZ_NO_CLIENT,
        AUTHZ_DENY_WITH_PERMIT_PROFILE,
    )
    permitted, denied = parse_authorization_logs(DAY, log_dir)
    assert permitted == {
        ("collector", "192.0.2.10", "198.51.100.4"): 1,
        ("alice", "192.0.2.20", "192.0.2.20"): 1,
    }
    assert denied == {("alice", "192.0.2.20", "192.0.2.20"): 1}


def test_accounting_statistics_count_every_line(tmp_path: Path) -> None:
    log_dir = _write(
        tmp_path,
        "accounting",
        ACCT_NO_CLIENT,
        ACCT_LOCALHOST,
        ACCT_UNKNOWN_HOST,
        ACCT_CONSOLE,
    )
    start, stop = parse_accounting_logs(DAY, log_dir)
    assert start == {
        ("collector", "192.0.2.30", "192.0.2.30"): 1,
        ("collector", "192.0.2.31", "192.0.2.31"): 1,
        ("root", "192.0.2.33", "192.0.2.33"): 1,
    }
    assert stop == {("collector", "192.0.2.32", "192.0.2.32"): 1}


# --- alert evaluator ------------------------------------------------------------


def test_alert_evaluator_reads_the_same_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = Path(
        _write(tmp_path / "a", "authentication", AUTH_NO_CLIENT, AUTH_EMPTY_PORT)
    )
    authz = Path(
        _write(tmp_path / "z", "authorization", AUTHZ_DENY_WITH_PERMIT_PROFILE)
    )
    paths = {
        "authentication": [build_log_file_path(DAY, "authentication", f"{auth}/")],
        "authorization": [build_log_file_path(DAY, "authorization", f"{authz}/")],
    }
    monkeypatch.setattr(
        alert_evaluator,
        "_log_paths_for_window",
        lambda _start, _now, log_type: paths[log_type],
    )
    start = datetime(2026, 11, 7, tzinfo=timezone.utc)
    now = datetime(2026, 11, 9, tzinfo=timezone.utc)

    window = alert_evaluator._parse_auth_log(start, now)
    assert window.fail_by_user == {"alice": 1}
    assert window.fail_by_ip == {"192.0.2.20": 1}
    assert window.seen_ips == {"192.0.2.20", "198.51.100.4"}

    deny_by_user, deny_by_nas = alert_evaluator._parse_authz_log(start, now)
    assert deny_by_user == {"alice": 1}
    assert deny_by_nas == {"192.0.2.20": 1}


# --- lines without a username (#400 follow-up) ---------------------------------

# The reporter's shape: an authorization request that carried no username,
# logged with only the NAS and the result.
AUTHZ_NO_USER = _line("192.0.2.10", "", "", "", "", "deny", "", "")
AUTH_NO_USER = _line("192.0.2.11", "", "tty1", "198.51.100.9", "shell login failed")


def test_a_line_without_username_is_kept() -> None:
    fields = split_log_line(AUTHZ_NO_USER)
    assert fields is not None
    assert fields.username is None
    assert fields.nas_ip == "192.0.2.10"

    event = parse_log_line("authorization", AUTHZ_NO_USER)
    assert event is not None
    assert event.username is None
    assert event.result == "deny"
    assert event.command is None

    msg = format_tacacs_syslog("authorization", event, AUTHZ_NO_USER)
    assert "username=- nas_ip=192.0.2.10 port=- client_ip=- result=deny" in msg


def test_statistics_skip_a_line_without_username(tmp_path: Path) -> None:
    log_dir = _write(tmp_path / "z", "authorization", AUTHZ_NO_USER, AUTHZ_NO_CLIENT)
    permitted, denied = parse_authorization_logs(DAY, log_dir)
    assert permitted == {("alice", "192.0.2.20", "192.0.2.20"): 1}
    assert denied == {}

    log_dir = _write(tmp_path / "a", "authentication", AUTH_NO_USER)
    assert parse_authentication_logs(DAY, log_dir) == ({}, {})

    no_user_acct = _line("192.0.2.30", "", "", "", "stop", "shell", "exit")
    log_dir = _write(tmp_path / "c", "accounting", no_user_acct)
    assert parse_accounting_logs(DAY, log_dir) == ({}, {})


def test_alerts_count_a_line_without_username_per_nas_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    auth = _write(tmp_path / "a", "authentication", AUTH_NO_USER)
    authz = _write(tmp_path / "z", "authorization", AUTHZ_NO_USER)
    paths = {
        "authentication": [build_log_file_path(DAY, "authentication", auth)],
        "authorization": [build_log_file_path(DAY, "authorization", authz)],
    }
    monkeypatch.setattr(
        alert_evaluator,
        "_log_paths_for_window",
        lambda _start, _now, log_type: paths[log_type],
    )
    start = datetime(2026, 11, 7, tzinfo=timezone.utc)
    now = datetime(2026, 11, 9, tzinfo=timezone.utc)

    deny_by_user, deny_by_nas = alert_evaluator._parse_authz_log(start, now)
    assert deny_by_user == {}
    assert deny_by_nas == {"192.0.2.10": 1}

    window = alert_evaluator._parse_auth_log(start, now)
    assert window.fail_by_user == {}
    assert window.fail_by_ip == {"198.51.100.9": 1}
    assert window.fail_by_nas == {"192.0.2.11": 1}
    # new-user / new-source-IP baselines come from the statistics, which skip it
    assert window.by_user == {} and window.by_ip == {}


# --- one rule for authentication outcomes (#400 follow-up) ---------------------


@pytest.mark.parametrize(
    ("message", "outcome"),
    [
        ("shell login succeeded", "success"),
        ("pap login succeeded", "success"),
        ("shell login failed", "fail"),
        ("pap login failed [Invalid credentials.]", "fail"),
        ("shell login denied by ACL", "fail"),
        ("password change failed [Password change rejected by policy.]", None),
        ("password change succeeded", None),
    ],
)
def test_authentication_outcome(message: str, outcome: str | None) -> None:
    assert authentication_outcome(message) == outcome


PASSWORD_CHANGE_FAILED = _line(
    "192.0.2.40",
    "carol",
    "ssh",
    "198.51.100.5",
    "password change failed [Password change rejected by policy.]",
)
PASSWORD_CHANGE_OK = _line(
    "192.0.2.40", "carol", "ssh", "198.51.100.5", "password change succeeded"
)
LOGIN_DENIED_BY_ACL = _line(
    "192.0.2.40", "carol", "ssh", "198.51.100.5", "shell login denied by ACL"
)


def test_collector_live_today_and_alerts_agree_on_logins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A password change is not a login anywhere: today's live numbers must
    not shrink once the day is collected, and a password-policy rejection
    must not feed brute-force alerts."""
    lines = (
        PASSWORD_CHANGE_FAILED,
        PASSWORD_CHANGE_FAILED,
        PASSWORD_CHANGE_OK,
        LOGIN_DENIED_BY_ACL,
        AUTH_EMPTY_PORT,
    )
    log_dir = _write(tmp_path, "authentication", *lines)
    key = ("carol", "192.0.2.40", "198.51.100.5")

    ok, failed = parse_authentication_logs(DAY, log_dir)
    assert ok == {("collector", "192.0.2.10", "198.51.100.4"): 1}
    assert failed == {key: 1}

    monkeypatch.setattr(aaa_statistics, "local_today", lambda: DAY)
    monkeypatch.setattr(settings, "TACACS_LOG_DIRECTORY", log_dir)
    live = {
        (r["username"], r["nas_ip"], r["user_source_ip"]): (
            r["success_count"],
            r["fail_count"],
        )
        for r in aaa_statistics.parse_local_today_authentication_details()
    }
    assert live == {
        ("collector", "192.0.2.10", "198.51.100.4"): (1, 0),
        key: (0, 1),
    }

    path = build_log_file_path(DAY, "authentication", log_dir)
    monkeypatch.setattr(alert_evaluator, "_log_paths_for_window", lambda *_a: [path])
    window = alert_evaluator._parse_auth_log(
        datetime(2026, 11, 7, tzinfo=timezone.utc),
        datetime(2026, 11, 9, tzinfo=timezone.utc),
    )
    assert window.fail_by_user == {"carol": 1}
    # the password change is not a successful login for the login-hour rule
    assert window.by_user["carol"].success == 0
    assert window.by_user["carol"].logins == []

    # the Events tab still shows each line with its own result
    event = parse_log_line("authentication", PASSWORD_CHANGE_FAILED)
    assert event is not None and event.result == "failed"


# --- RADIUS lines in the shared files ----------------------------------------
#
# The shape tac_plus-ng writes with the radius.access / radius.accounting
# formats from crud/tacacs_configs.py, checked against the binary
# (tests/core/test_radius_binary.py).

RADIUS_AUTH_OK = _line(
    "192.0.2.50",
    "alice",
    "",
    "198.51.100.7",
    "radius pap login succeeded\tMikroTik:MikroTik-Group=full",
)
RADIUS_AUTH_FAIL = _line(
    "192.0.2.50", "alice", "", "198.51.100.7", "radius pap login failed\t"
)
# Reply attributes come after the verdict and may say anything.
RADIUS_AUTH_FAIL_SPOOF = _line(
    "192.0.2.50",
    "mallory",
    "",
    "198.51.100.8",
    'radius pap login failed\tReply-Message="login succeeded"',
)
RADIUS_ACCT_START = _line(
    "192.0.2.50",
    "alice",
    "",
    "198.51.100.7",
    "start\tradius\tUser-Name=alice Acct-Status-Type=Start Acct-Session-Id=s1",
)
# Attributes are written by whoever sends the request: a User-Name of "stop".
RADIUS_ACCT_UPDATE = _line(
    "192.0.2.50",
    "stop",
    "",
    "198.51.100.7",
    "update\tradius\tUser-Name=stop Acct-Status-Type=Interim-Update",
)


def test_radius_authentication_lines_parse_like_tacacs() -> None:
    ok = parse_log_line("authentication", RADIUS_AUTH_OK)
    assert ok is not None
    assert (ok.username, ok.nas_ip, ok.client_ip) == (
        "alice",
        "192.0.2.50",
        "198.51.100.7",
    )
    assert ok.result == "success"
    assert ok.protocol == "radius"

    fail = parse_log_line("authentication", RADIUS_AUTH_FAIL)
    assert fail is not None and fail.result == "failed" and fail.protocol == "radius"


def test_tacacs_lines_are_tacacs() -> None:
    for log_type, line in (
        ("authentication", AUTH_EMPTY_PORT),
        ("authorization", AUTHZ_EMPTY_PORT),
        ("accounting", ACCT_NO_CLIENT),
    ):
        event = parse_log_line(log_type, line)
        assert event is not None and event.protocol == "tacacs"


def test_reply_attributes_cannot_turn_a_failed_login_into_success() -> None:
    fields = split_log_line(RADIUS_AUTH_FAIL_SPOOF)
    assert fields is not None
    assert authentication_outcome(fields.message) == "fail"
    event = parse_log_line("authentication", RADIUS_AUTH_FAIL_SPOOF)
    assert event is not None and event.result == "failed"


def test_radius_failures_reach_statistics_and_alerts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    log_dir = _write(
        tmp_path,
        "authentication",
        RADIUS_AUTH_OK,
        RADIUS_AUTH_FAIL,
        RADIUS_AUTH_FAIL_SPOOF,
    )
    ok, failed = parse_authentication_logs(DAY, log_dir)
    assert ok == {("alice", "192.0.2.50", "198.51.100.7"): 1}
    assert failed == {
        ("alice", "192.0.2.50", "198.51.100.7"): 1,
        ("mallory", "192.0.2.50", "198.51.100.8"): 1,
    }

    path = build_log_file_path(DAY, "authentication", log_dir)
    monkeypatch.setattr(alert_evaluator, "_log_paths_for_window", lambda *_a: [path])
    window = alert_evaluator._parse_auth_log(
        datetime(2026, 11, 7, tzinfo=timezone.utc),
        datetime(2026, 11, 9, tzinfo=timezone.utc),
    )
    assert window.fail_by_user == {"alice": 1, "mallory": 1}


def test_radius_accounting_lines() -> None:
    start = parse_log_line("accounting", RADIUS_ACCT_START)
    assert start is not None
    assert (start.result, start.protocol) == ("start", "radius")
    assert start.command == "User-Name=alice Acct-Status-Type=Start Acct-Session-Id=s1"

    # an interim update is neither start nor stop, whatever the attributes say
    update = parse_log_line("accounting", RADIUS_ACCT_UPDATE)
    assert update is not None
    assert (update.result, update.protocol) == ("unknown", "radius")


def test_radius_accounting_statistics(tmp_path: Path) -> None:
    log_dir = _write(tmp_path, "accounting", RADIUS_ACCT_START, RADIUS_ACCT_UPDATE)
    starts, stops = parse_accounting_logs(DAY, log_dir)
    assert starts == {("alice", "192.0.2.50", "198.51.100.7"): 1}
    assert stops == {}
