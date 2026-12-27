"""Behavior specific to the SQLite adapter."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

import pytest

from traffic_service.modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)
from traffic_service.modules.traffic_lights.adapters.sqlite.schema import create_schema
from traffic_service.modules.traffic_lights.application.service import (
    TrafficLightService,
)
from traffic_service.modules.traffic_lights.domain.errors import (
    ConcurrentStateChange,
    InvalidStateTransition,
)
from traffic_service.modules.traffic_lights.domain.models import (
    LightState,
    TrafficLight,
)
from traffic_service.shared.errors import StorageError
from traffic_service.shared.sqlite import open_connection, prepare_database
from traffic_service.shared.write_queue import SqliteWriteQueue


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "lights.db"
    prepare_database(path)
    create_schema(path)
    return path


@pytest.fixture
def writes(db_path):
    queue = SqliteWriteQueue(db_path)
    yield queue
    queue.close()


@pytest.fixture
def repository(db_path, writes):
    return SqliteTrafficLightRepository(db_path, writes)


def insert_raw(path, light_id, state, name="Main", *, skip_checks=False) -> None:
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(f"PRAGMA ignore_check_constraints = {int(skip_checks)}")
        connection.execute(
            "INSERT INTO traffic_lights (id, name, state) VALUES (?, ?, ?)",
            (light_id, name, state),
        )


def test_data_survives_reopening_and_repeated_schema_setup(
    db_path, writes, repository
) -> None:
    light = TrafficLight.create("Main")
    repository.add(light)
    writes.close()

    prepare_database(db_path)
    create_schema(db_path)

    assert SqliteTrafficLightRepository(db_path, writes).get(light.id) == light


@pytest.mark.parametrize("state", ["blue", "RED", "", None])
def test_database_rejects_unknown_color(db_path, state) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_raw(db_path, str(TrafficLight.create("Main").id), state)


@pytest.mark.parametrize(
    ("light_id", "state"),
    [("not-a-uuid", "red"), ("7f2c1c7e-3c39-4a53-9d0e-0a4a3f1f8a10", "blue")],
)
def test_corrupt_row_is_reported(db_path, repository, light_id, state) -> None:
    insert_raw(db_path, light_id, state, skip_checks=True)

    with pytest.raises(StorageError):
        repository.list_page(1000, 0).items


def test_corrupt_name_is_reported(db_path, repository) -> None:
    light_id = "7f2c1c7e-3c39-4a53-9d0e-0a4a3f1f8a10"
    insert_raw(db_path, light_id, "red", name="", skip_checks=True)

    with pytest.raises(StorageError):
        repository.list_page(1000, 0)


@pytest.mark.parametrize("name", ["", "x" * 51, None])
def test_database_rejects_invalid_name(db_path, name) -> None:
    with pytest.raises(sqlite3.IntegrityError):
        insert_raw(db_path, str(uuid4()), "red", name=name)


def test_lights_from_before_names_existed_are_kept(tmp_path) -> None:
    path = tmp_path / "old.db"
    ids = [str(uuid4()) for _ in range(3)]
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute(
            """CREATE TABLE traffic_lights (
                position INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT NOT NULL UNIQUE,
                state TEXT NOT NULL CHECK (state IN ('red', 'yellow', 'green'))
            )"""
        )
        connection.executemany(
            "INSERT INTO traffic_lights (id, state) VALUES (?, ?)",
            zip(ids, ("red", "green", "yellow"), strict=True),
        )

    prepare_database(path)
    create_schema(path)
    create_schema(path)

    writes = SqliteWriteQueue(path)
    repository = SqliteTrafficLightRepository(path, writes)
    repository.add(TrafficLight.create("Main"))
    items = repository.list_page(1000, 0).items
    writes.close()
    assert [str(light.id) for light in items[:3]] == ids
    assert [(light.name, light.state.value) for light in items] == [
        ("רמזור 1", "red"),
        ("רמזור 2", "green"),
        ("רמזור 3", "yellow"),
        ("Main", "red"),
    ]


def test_missing_table_is_a_storage_error(db_path, repository) -> None:
    with open_connection(db_path) as connection:
        connection.execute("DROP TABLE traffic_lights")

    with pytest.raises(StorageError):
        repository.list_page(1000, 0).items
    with pytest.raises(StorageError):
        repository.add(TrafficLight.create("Main"))


def test_unreachable_database_is_a_storage_error(tmp_path) -> None:
    with pytest.raises(StorageError):
        create_schema(tmp_path / "missing" / "lights.db")


def test_file_that_is_not_a_database_is_a_storage_error(tmp_path) -> None:
    path = tmp_path / "notes.db"
    path.write_text("this is not a database" * 100)

    with pytest.raises(StorageError):
        create_schema(path)


def test_failed_operation_is_rolled_back(db_path, repository) -> None:
    light = TrafficLight.create("Main")

    with pytest.raises(RuntimeError), open_connection(db_path) as connection:
        connection.execute(
            "INSERT INTO traffic_lights (id, name, state) VALUES (?, ?, ?)",
            (str(light.id), light.name, light.state.value),
        )
        raise RuntimeError("failure before commit")

    assert repository.list_page(1000, 0).items == []


def test_connections_are_closed(db_path) -> None:
    with open_connection(db_path) as connection:
        pass

    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_burst_of_parallel_writes_all_succeed(repository) -> None:
    lights = [TrafficLight.create("Main") for _ in range(200)]

    with ThreadPoolExecutor(32) as executor:
        list(executor.map(repository.add, lights))

    assert {light.id for light in repository.list_page(1000, 0).items} == {x.id for x in lights}


def test_reading_works_while_another_connection_writes(db_path, repository) -> None:
    light = TrafficLight.create("Main")
    repository.add(light)

    with closing(sqlite3.connect(db_path)) as writer:
        writer.execute("BEGIN EXCLUSIVE")
        assert repository.list_page(1000, 0).items == [light]


def test_only_one_simultaneous_change_succeeds(repository) -> None:
    service = TrafficLightService(repository)
    light = service.create("Main")
    workers = 8
    barrier = Barrier(workers)

    def turn_green(_: int) -> bool:
        barrier.wait()
        try:
            service.change_state(light.id, LightState.GREEN)
        except (ConcurrentStateChange, InvalidStateTransition):
            return False
        return True

    with ThreadPoolExecutor(workers) as executor:
        results = list(executor.map(turn_green, range(workers)))

    assert results.count(True) == 1
    assert service.get(light.id).state is LightState.GREEN
