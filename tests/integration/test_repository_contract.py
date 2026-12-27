"""The same behavior is required from every TrafficLightRepository."""

from uuid import uuid4

import pytest

from tests.fakes import InMemoryTrafficLightRepository
from traffic_service.modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)
from traffic_service.modules.traffic_lights.adapters.sqlite.schema import create_schema
from traffic_service.modules.traffic_lights.domain.models import (
    LightState,
    TrafficLight,
)
from traffic_service.shared.errors import StorageError
from traffic_service.shared.sqlite import prepare_database
from traffic_service.shared.write_queue import SqliteWriteQueue


@pytest.fixture(params=["memory", "sqlite"])
def repository(request, tmp_path):
    if request.param == "memory":
        yield InMemoryTrafficLightRepository()
        return
    path = tmp_path / "lights.db"
    prepare_database(path)
    create_schema(path)
    writes = SqliteWriteQueue(path)
    yield SqliteTrafficLightRepository(path, writes)
    writes.close()


def test_added_light_can_be_read(repository) -> None:
    light = TrafficLight.create()
    repository.add(light)

    assert repository.get(light.id) == light


def test_unknown_light_is_none(repository) -> None:
    assert repository.get(uuid4()) is None


def test_list_keeps_creation_order(repository) -> None:
    assert repository.list_all() == []
    lights = [TrafficLight.create() for _ in range(20)]
    for light in lights:
        repository.add(light)

    assert repository.list_all() == lights


@pytest.mark.parametrize("state", LightState)
def test_every_color_is_stored(repository, state) -> None:
    light = TrafficLight(id=uuid4(), state=state)
    repository.add(light)

    assert repository.get(light.id) == light


def test_duplicate_id_is_rejected_and_original_kept(repository) -> None:
    light = TrafficLight.create()
    repository.add(light)

    with pytest.raises(StorageError):
        repository.add(TrafficLight(id=light.id, state=LightState.GREEN))

    assert repository.list_all() == [light]


def test_update_changes_only_the_given_light(repository) -> None:
    light, other = TrafficLight.create(), TrafficLight.create()
    repository.add(light)
    repository.add(other)
    changed = light.change_state(LightState.GREEN)

    assert repository.update(changed, expected_state=LightState.RED) is True
    assert repository.list_all() == [changed, other]


def test_update_with_stale_state_changes_nothing(repository) -> None:
    light = TrafficLight.create()
    repository.add(light)
    changed = light.change_state(LightState.GREEN)

    assert repository.update(changed, expected_state=LightState.YELLOW) is False
    assert repository.get(light.id) == light


def test_update_of_unknown_light_creates_nothing(repository) -> None:
    light = TrafficLight.create()

    assert repository.update(light, expected_state=LightState.RED) is False
    assert repository.list_all() == []
