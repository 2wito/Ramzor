"""The same behavior is required from every TrafficLightRepository."""

from uuid import uuid4

import pytest

from tests.fakes import InMemoryTrafficLightRepository
from traffic_service.modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)
from traffic_service.modules.traffic_lights.adapters.sqlite.schema import create_schema
from traffic_service.modules.traffic_lights.application.ports import TrafficLightPage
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
    light = TrafficLight.create("Main")
    repository.add(light)

    assert repository.get(light.id) == light


def test_unknown_light_is_none(repository) -> None:
    assert repository.get(uuid4()) is None


def test_list_keeps_creation_order(repository) -> None:
    assert repository.list_page(1000, 0).items == []
    lights = [TrafficLight.create("Main") for _ in range(20)]
    for light in lights:
        repository.add(light)

    assert repository.list_page(1000, 0).items == lights


def test_pages_cover_everything_once(repository) -> None:
    lights = [TrafficLight.create("Main") for _ in range(7)]
    for light in lights:
        repository.add(light)

    pages = [repository.list_page(limit=3, offset=offset) for offset in (0, 3, 6, 9)]

    assert [page.items for page in pages] == [lights[:3], lights[3:6], lights[6:], []]
    assert {page.total for page in pages} == {7}


@pytest.mark.parametrize("state", LightState)
def test_every_color_is_stored(repository, state) -> None:
    light = TrafficLight(id=uuid4(), name="Main", state=state)
    repository.add(light)

    assert repository.get(light.id) == light


def test_duplicate_id_is_rejected_and_original_kept(repository) -> None:
    light = TrafficLight.create("Main")
    repository.add(light)

    with pytest.raises(StorageError):
        repository.add(TrafficLight(id=light.id, name="Main", state=LightState.GREEN))

    assert repository.list_page(1000, 0).items == [light]


def test_update_changes_only_the_given_light(repository) -> None:
    light, other = TrafficLight.create("Main"), TrafficLight.create("Main")
    repository.add(light)
    repository.add(other)
    changed = light.change_state(LightState.GREEN)

    assert repository.update(changed, expected_state=LightState.RED) is True
    assert repository.list_page(1000, 0).items == [changed, other]


def test_update_with_stale_state_changes_nothing(repository) -> None:
    light = TrafficLight.create("Main")
    repository.add(light)
    changed = light.change_state(LightState.GREEN)

    assert repository.update(changed, expected_state=LightState.YELLOW) is False
    assert repository.get(light.id) == light


def test_rename_and_state_change_do_not_undo_each_other(repository) -> None:
    light, other = TrafficLight.create("Old"), TrafficLight.create("Other")
    repository.add(light)
    repository.add(other)

    assert repository.rename(light.id, "New") is True
    assert repository.update(light.change_state(LightState.GREEN), LightState.RED) is True

    changed = TrafficLight(light.id, "New", LightState.GREEN)
    assert repository.list_page(1000, 0).items == [changed, other]


def test_delete_removes_only_the_given_light(repository) -> None:
    lights = [TrafficLight.create(name) for name in ("a", "b", "c")]
    for light in lights:
        repository.add(light)

    assert repository.delete(lights[1].id) is True
    assert repository.delete(lights[1].id) is False
    assert repository.list_page(1000, 0) == TrafficLightPage([lights[0], lights[2]], 2)


def test_rename_of_unknown_light_creates_nothing(repository) -> None:
    assert repository.rename(uuid4(), "New") is False
    assert repository.list_page(1000, 0).items == []


def test_update_of_unknown_light_creates_nothing(repository) -> None:
    light = TrafficLight.create("Main")

    assert repository.update(light, expected_state=LightState.RED) is False
    assert repository.list_page(1000, 0).items == []
