"""A queue that lets a single thread do all SQLite writes."""

import sqlite3
from collections.abc import Callable
from concurrent.futures import Future, wait
from contextlib import suppress
from pathlib import Path
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from typing import Any, NamedTuple, TypeVar

from .errors import StorageBusy, StorageError
from .sqlite import LOCK_TIMEOUT_SECONDS

MAX_BATCH_SIZE = 100
MAX_WAIT_SECONDS = 2

T = TypeVar("T")
Operation = Callable[[sqlite3.Connection], T]


class _Job(NamedTuple):
    operation: Operation[Any]
    future: Future


class _Outcome(NamedTuple):
    result: Any = None
    error: Exception | None = None


class SqliteWriteQueue:
    """Saves writes in order, and saves all waiting writes in one commit.

    SQLite allows one writer at a time and each commit waits for the disk, so sharing
    a commit is much faster than competing for the lock. Callers get their result only
    after the commit, and a failed operation does not affect the others.
    """

    def __init__(
        self,
        path: Path,
        lock_timeout: float = LOCK_TIMEOUT_SECONDS,
        max_wait: float = MAX_WAIT_SECONDS,
    ) -> None:
        self._max_wait = max_wait
        self._connection = _connect(path, lock_timeout)
        self._jobs: SimpleQueue[_Job | None] = SimpleQueue()
        self._closed = False
        self._close_lock = Lock()
        self._writer = Thread(target=self._work, name="sqlite-writer", daemon=True)
        self._writer.start()

    def run(self, operation: Operation[T]) -> T:
        """Run the operation in the writer thread and wait until it is saved.

        Raise StorageBusy if it could not start in time, so that a locked database
        does not hold every request thread.
        """
        future = self.enqueue(operation)
        wait([future], timeout=self._max_wait)
        if future.cancel():
            raise StorageBusy("The database is busy")
        try:
            return future.result()
        except sqlite3.Error as error:
            raise StorageError("SQLite write failed") from error

    def enqueue(self, operation: Operation[T]) -> "Future[T]":
        """Add the operation to the queue without waiting for it."""
        future: Future[T] = Future()
        with self._close_lock:
            if self._closed:
                raise StorageError("The write queue is closed")
            self._jobs.put(_Job(operation, future))
        return future

    def close(self) -> None:
        """Save everything already in the queue, then stop."""
        with self._close_lock:
            if not self._closed:
                self._closed = True
                self._jobs.put(None)
        self._writer.join()

    def _work(self) -> None:
        while (job := self._jobs.get()) is not None:
            batch, is_last = self._collect_batch(job)
            self._save(batch)
            if is_last:
                break
        self._connection.close()

    def _collect_batch(self, first: _Job) -> tuple[list[_Job], bool]:
        batch = [first]
        while len(batch) < MAX_BATCH_SIZE:
            try:
                job = self._jobs.get_nowait()
            except Empty:
                break
            if job is None:
                return batch, True
            batch.append(job)
        return batch, False

    def _save(self, batch: list[_Job]) -> None:
        begin_error = self._begin()
        jobs = _claim(batch)
        if begin_error is None:
            outcomes = self._commit(jobs)
        else:
            outcomes = [_Outcome(error=begin_error)] * len(jobs)
        for job, outcome in zip(jobs, outcomes, strict=True):
            _deliver(job.future, outcome)

    def _begin(self) -> Exception | None:
        """Wait for the database lock and return the error, if there was one."""
        try:
            self._connection.execute("BEGIN IMMEDIATE")
        except Exception as error:
            self._roll_back()
            return error
        return None

    def _commit(self, jobs: list[_Job]) -> list[_Outcome]:
        try:
            outcomes = [self._attempt(job.operation) for job in jobs]
            self._connection.execute("COMMIT")
        except Exception as error:
            self._roll_back()
            return [_Outcome(error=error)] * len(jobs)
        return outcomes

    def _attempt(self, operation: Operation[Any]) -> _Outcome:
        """Run one operation so that its failure undoes only its own changes."""
        self._connection.execute("SAVEPOINT operation")
        try:
            outcome = _Outcome(result=operation(self._connection))
        except Exception as error:
            self._connection.execute("ROLLBACK TO operation")
            outcome = _Outcome(error=error)
        self._connection.execute("RELEASE operation")
        return outcome

    def _roll_back(self) -> None:
        # If this fails too, the writer must survive: the next batch fails and retries it.
        with suppress(sqlite3.Error):
            if self._connection.in_transaction:
                self._connection.execute("ROLLBACK")


def _connect(path: Path, lock_timeout: float) -> sqlite3.Connection:
    try:
        # Transactions are managed here, so the driver's own handling is turned off.
        return sqlite3.connect(
            path, timeout=lock_timeout, isolation_level=None, check_same_thread=False
        )
    except sqlite3.Error as error:
        raise StorageError("SQLite connection failed") from error


def _claim(batch: list[_Job]) -> list[_Job]:
    """Return the jobs whose callers still wait. From here they cannot give up."""
    return [job for job in batch if job.future.set_running_or_notify_cancel()]


def _deliver(future: Future, outcome: _Outcome) -> None:
    if outcome.error is not None:
        future.set_exception(outcome.error)
    else:
        future.set_result(outcome.result)
