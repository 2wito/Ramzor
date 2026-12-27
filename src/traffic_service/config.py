"""Settings read from the environment."""

import os
from pathlib import Path

DEFAULT_DB_PATH = Path("traffic.db")
DEFAULT_RATE_LIMIT = 50


def get_db_path() -> Path:
    value = _read("TRAFFIC_DB_PATH")
    return Path(value) if value else DEFAULT_DB_PATH


def get_rate_limit() -> int:
    """Return the allowed requests per second for each client. Zero means no limit."""
    value = _read("TRAFFIC_RATE_LIMIT")
    if not value:
        return DEFAULT_RATE_LIMIT
    if not value.isdecimal():
        raise ValueError(f"TRAFFIC_RATE_LIMIT must be a whole number, not {value!r}")
    return int(value)


def _read(name: str) -> str:
    return os.environ.get(name, "").strip()
