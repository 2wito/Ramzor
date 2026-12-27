"""SQLite connection handling shared by all modules."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .errors import StorageError

LOCK_TIMEOUT_SECONDS = 15


@contextmanager
def open_connection(path: Path) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on failure, and always close.

    Every call opens a new connection, so ":memory:" databases are not supported.
    """
    try:
        connection = sqlite3.connect(path, timeout=LOCK_TIMEOUT_SECONDS)
        with closing(connection), connection:
            yield connection
    except sqlite3.Error as error:
        raise StorageError("SQLite operation failed") from error


def prepare_database(path: Path) -> None:
    """Turn on WAL, so bursts of writes queue up and never block reads.

    The setting is stored in the database file.
    """
    with open_connection(path) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
