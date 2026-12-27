"""One writer saves waiting writes together, without mixing up their results."""

import sqlite3
from contextlib import closing
from threading import Event
from time import sleep

import pytest

from traffic_service.shared.errors import StorageBusy, StorageError
from traffic_service.shared.sqlite import open_connection, prepare_database
from traffic_service.shared.write_queue import SqliteWriteQueue


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "queue.db"
    prepare_database(path)
    with open_connection(path) as connection:
        connection.execute("CREATE TABLE numbers (value INTEGER UNIQUE)")
    return path


@pytest.fixture
def writes(db_path):
    queue = SqliteWriteQueue(db_path, lock_timeout=0.2)
    yield queue
    queue.close()


def insert(value):
    def operation(connection):
        connection.execute("INSERT INTO numbers VALUES (?)", (value,))
        return value

    return operation


def saved_numbers(path) -> list[int]:
    with open_connection(path) as connection:
        rows = connection.execute("SELECT value FROM numbers ORDER BY rowid")
        return [value for (value,) in rows]


def hold_writer(writes) -> tuple[Event, list[str]]:
    """Keep the writer busy so later writes pile up. Also record its SQL."""
    started, release, statements = Event(), Event(), []

    def operation(connection):
        connection.set_trace_callback(statements.append)
        started.set()
        assert release.wait(5)

    writes.enqueue(operation)
    assert started.wait(5)
    return release, statements


def test_result_is_returned_after_the_write_is_saved(writes, db_path) -> None:
    assert writes.run(insert(1)) == 1
    assert saved_numbers(db_path) == [1]


def test_waiting_writes_share_one_commit_and_keep_their_order(writes, db_path) -> None:
    release, statements = hold_writer(writes)
    waiting = [writes.enqueue(insert(value)) for value in range(20)]
    release.set()

    assert [future.result(5) for future in waiting] == list(range(20))
    assert saved_numbers(db_path) == list(range(20))
    assert statements.count("COMMIT") == 2


def test_failed_write_does_not_affect_its_neighbors(writes, db_path) -> None:
    def fail_after_insert(connection):
        insert(99)(connection)
        raise RuntimeError("business failure")

    release, _ = hold_writer(writes)
    first, duplicate, broken, last = (
        writes.enqueue(operation)
        for operation in (insert(1), insert(1), fail_after_insert, insert(2))
    )
    release.set()

    assert first.result(5) == 1
    assert last.result(5) == 2
    assert isinstance(duplicate.exception(5), sqlite3.IntegrityError)
    assert isinstance(broken.exception(5), RuntimeError)
    assert saved_numbers(db_path) == [1, 2]


def test_run_hides_sqlite_errors(writes) -> None:
    writes.run(insert(1))

    with pytest.raises(StorageError):
        writes.run(insert(1))


def test_locked_database_fails_the_write_and_then_recovers(writes, db_path) -> None:
    with closing(sqlite3.connect(db_path)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(StorageError):
            writes.run(insert(1))

    assert writes.run(insert(2)) == 2
    assert saved_numbers(db_path) == [2]


def test_write_that_waits_too_long_gives_up_and_is_never_saved(db_path) -> None:
    writes = SqliteWriteQueue(db_path, lock_timeout=5, max_wait=0.1)
    with closing(sqlite3.connect(db_path)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(StorageBusy):
            writes.run(insert(1))

    assert writes.enqueue(insert(2)).result(5) == 2
    writes.close()
    assert saved_numbers(db_path) == [2]


def test_writer_survives_when_everyone_gave_up_and_the_lock_fails(db_path) -> None:
    writes = SqliteWriteQueue(db_path, lock_timeout=0.3, max_wait=0.05)
    with closing(sqlite3.connect(db_path)) as other:
        other.execute("BEGIN IMMEDIATE")
        with pytest.raises(StorageBusy):
            writes.run(insert(1))
        sleep(0.5)

    assert writes.enqueue(insert(2)).result(5) == 2
    writes.close()
    assert saved_numbers(db_path) == [2]


def test_write_that_already_started_is_not_abandoned(db_path) -> None:
    writes = SqliteWriteQueue(db_path, max_wait=0.05)

    def slow_insert(connection):
        sleep(0.2)
        return insert(1)(connection)

    assert writes.run(slow_insert) == 1
    writes.close()
    assert saved_numbers(db_path) == [1]


@pytest.mark.parametrize(
    "statement",
    [
        pytest.param("ROLLBACK", id="transaction already gone"),
        pytest.param("RELEASE operation", id="transaction left open"),
    ],
)
def test_broken_transaction_fails_the_whole_batch_and_then_recovers(
    writes, db_path, statement
) -> None:
    release, _ = hold_writer(writes)
    first = writes.enqueue(insert(1))
    second = writes.enqueue(lambda connection: connection.execute(statement))
    release.set()

    assert isinstance(first.exception(5), sqlite3.Error)
    assert isinstance(second.exception(5), sqlite3.Error)
    assert writes.run(insert(3)) == 3
    assert saved_numbers(db_path) == [3]


def test_close_saves_waiting_writes_and_rejects_new_ones(writes, db_path) -> None:
    waiting = [writes.enqueue(insert(value)) for value in range(150)]

    writes.close()
    writes.close()

    assert all(future.done() for future in waiting)
    assert len(saved_numbers(db_path)) == 150
    with pytest.raises(StorageError):
        writes.run(insert(999))


def test_unreachable_database_is_reported_at_start(tmp_path) -> None:
    with pytest.raises(StorageError):
        SqliteWriteQueue(tmp_path / "missing" / "queue.db")
