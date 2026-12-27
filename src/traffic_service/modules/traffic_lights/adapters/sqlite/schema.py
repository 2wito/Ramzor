"""Traffic lights table definition."""

from pathlib import Path

from .....shared.sqlite import open_connection

CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS traffic_lights (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    state TEXT NOT NULL CHECK (state IN ('red', 'yellow', 'green'))
)
"""


def create_schema(path: Path) -> None:
    with open_connection(path) as connection:
        connection.execute(CREATE_TABLE)
