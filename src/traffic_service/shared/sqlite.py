"""SQLite connection handling shared by all modules."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from .errors import StorageError


@contextmanager
def open_connection(path: Path) -> Iterator[sqlite3.Connection]:
    """Commit on success, roll back on failure, and always close.

    Every call opens a new connection, so ":memory:" databases are not supported.
    """
    try:
        with closing(sqlite3.connect(path)) as connection, connection:
            yield connection
    except sqlite3.Error as error:
        raise StorageError("SQLite operation failed") from error
