"""Settings read from the environment."""

import os
from pathlib import Path

DEFAULT_DB_PATH = Path("traffic.db")


def get_db_path() -> Path:
    value = os.environ.get("TRAFFIC_DB_PATH", "").strip()
    return Path(value) if value else DEFAULT_DB_PATH
