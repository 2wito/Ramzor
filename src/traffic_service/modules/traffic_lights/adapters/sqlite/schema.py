"""Traffic lights table definition, and the upgrade from its first version."""

import sqlite3
from pathlib import Path

from .....shared.sqlite import open_connection

COLUMNS = """(
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    id TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 50),
    state TEXT NOT NULL CHECK (state IN ('red', 'yellow', 'green'))
)"""


def create_schema(path: Path) -> None:
    """Create the table, or upgrade it. Either everything is done or nothing is."""
    with open_connection(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        columns = _column_names(connection)
        if not columns:
            connection.execute(f"CREATE TABLE traffic_lights {COLUMNS}")
        elif "name" not in columns:
            _add_names(connection)


def _column_names(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute("SELECT name FROM pragma_table_info('traffic_lights')")
    return {name for (name,) in rows}


def _add_names(connection: sqlite3.Connection) -> None:
    """Name old lights by their order, as the web page used to show them."""
    connection.execute(f"CREATE TABLE new_traffic_lights {COLUMNS}")
    connection.execute(
        """
        INSERT INTO new_traffic_lights (position, id, name, state)
        SELECT position, id, 'רמזור ' || ROW_NUMBER() OVER (ORDER BY position), state
        FROM traffic_lights ORDER BY position
        """
    )
    connection.execute("DROP TABLE traffic_lights")
    connection.execute("ALTER TABLE new_traffic_lights RENAME TO traffic_lights")
