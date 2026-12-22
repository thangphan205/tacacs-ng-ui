"""
Where tac_plus-ng writes its logs — one definition for the writer and the readers (#465).

The generated config's ``log … { destination = … }`` lines and every reader
(statistics, alerts, SIEM, the TACACS Logs page) take the location from
``TACACS_LOG_DIRECTORY`` and the fixed layout
``{dir}/%Y/%m/<type>-%Y-%m-%d.log``. The ``*_logfile_destination`` columns of
``TacacsNgSetting`` are kept for compatibility but no longer decide anything:
an edited destination sent tac_plus-ng one way and the readers another, and
statistics, alerts and SIEM silently got nothing.
"""

import os
from typing import Any

from app.core.config import settings

LOG_TYPES = ("access", "authentication", "authorization", "accounting")

DESTINATION_FIELDS = {f"{t}_logfile_destination": t for t in LOG_TYPES}


def log_destination(log_type: str, log_directory: str | None = None) -> str:
    """The strftime destination tac_plus-ng is given for one log type."""
    return os.path.join(
        log_directory or settings.TACACS_LOG_DIRECTORY,
        f"%Y/%m/{log_type}-%Y-%m-%d.log",
    )


def log_destinations(log_directory: str | None = None) -> dict[str, str]:
    """All four ``*_logfile_destination`` values, keyed by field name."""
    return {
        field: log_destination(log_type, log_directory)
        for field, log_type in DESTINATION_FIELDS.items()
    }


def check_destination(field: str, value: str) -> str:
    """Refuse a destination other than the one TACACS_LOG_DIRECTORY gives."""
    expected = log_destination(DESTINATION_FIELDS[field])
    if value != expected:
        raise ValueError(
            f"{field} follows TACACS_LOG_DIRECTORY and cannot be changed "
            f"here (expected {expected!r}). Set TACACS_LOG_DIRECTORY instead."
        )
    return value


def with_log_destinations(values: dict[str, Any]) -> dict[str, Any]:
    """``values`` with the four destinations replaced by the derived ones."""
    return {**values, **log_destinations()}
