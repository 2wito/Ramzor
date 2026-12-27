"""Use cases, tested without a database or HTTP."""

from uuid import UUID, uuid4

import pytest

from tests.fakes import InMemoryTrafficLightRepository
from traffic_service.modules.traffic_lights.application.service import (
    TrafficLightService,
)
from traffic_service.modules.traffic_lights.domain.errors import (
    ConcurrentStateChange,
    InvalidName,
    InvalidStateTransition,
    TrafficLightNotFound,
)
from traffic_service.modules.traffic_lights.domain.models import (
    LightState,
    TrafficLight,
)


@pytest.fixture
def repository() -> InMemoryTrafficLightRepository:
    return InMemoryTrafficLightRepository()


@pytest.fixture
def service(repository: InMemoryTrafficLightRepository) -> TrafficLightService:
    return TrafficLightService(repository)


def test_create_stores_a_red_light(service, repository) -> None:
    light = service.create("Main")

    assert light.state is LightState.RED
    assert repository.get(light.id) == light


def test_get_returns_the_requested_light(service) -> None:
    service.create("Main")
    wanted = service.create("Main")

    assert service.get(wanted.id) == wanted


def test_get_unknown_light_fails(service) -> None:
    missing_id = uuid4()

    with pytest.raises(TrafficLightNotFound) as error:
        service.get(missing_id)

    assert error.value.light_id == missing_id


def test_list_is_empty_at_first(service) -> None:
    assert service.list_page(1000, 0).items == []


def test_list_returns_every_light(service) -> None:
    created = [service.create("Main"), service.create("Main")]

    assert service.list_page(1000, 0).items == created


def test_change_state_runs_the_full_cycle(service, repository) -> None:
    light_id = service.create("Main").id

    for state in (LightState.GREEN, LightState.YELLOW, LightState.RED):
        assert service.change_state(light_id, state).state is state
        assert repository.get(light_id).state is state


def test_change_state_leaves_other_lights_alone(service) -> None:
    changed, other = service.create("Main"), service.create("Main")

    service.change_state(changed.id, LightState.GREEN)

    assert service.get(other.id) == other


def test_forbidden_change_is_not_saved(service, repository) -> None:
    light = service.create("Main")

    with pytest.raises(InvalidStateTransition):
        service.change_state(light.id, LightState.YELLOW)

    assert repository.get(light.id) == light


def test_rename(service, repository) -> None:
    light, other = service.create("Old"), service.create("Other")
    service.change_state(light.id, LightState.GREEN)

    renamed = service.rename(light.id, " New ")

    assert renamed == TrafficLight(light.id, "New", LightState.GREEN)
    assert repository.list_page(1000, 0).items == [renamed, other]


def test_invalid_rename_is_not_saved(service, repository) -> None:
    light = service.create("Old")

    with pytest.raises(InvalidName):
        service.rename(light.id, " ")

    assert repository.get(light.id) == light


def test_delete(service, repository) -> None:
    light, other = service.create("Main"), service.create("Other")

    service.delete(light.id)

    assert repository.list_page(1000, 0).items == [other]
    for action in (
        lambda: service.get(light.id),
        lambda: service.delete(light.id),
        lambda: service.rename(light.id, "New"),
        lambda: service.change_state(light.id, LightState.GREEN),
    ):
        with pytest.raises(TrafficLightNotFound):
            action()


def test_change_state_of_unknown_light_fails(service, repository) -> None:
    with pytest.raises(TrafficLightNotFound):
        service.change_state(uuid4(), LightState.GREEN)

    assert repository.list_page(1000, 0).items == []


class RacingRepository(InMemoryTrafficLightRepository):
    """Simulates another request changing the light right after it is read."""

    def get(self, light_id: UUID) -> TrafficLight | None:
        light = super().get(light_id)
        self._lights[light_id] = TrafficLight(id=light_id, name="Main", state=LightState.YELLOW)
        return light


def test_concurrent_change_is_not_overwritten() -> None:
    repository = RacingRepository()
    service = TrafficLightService(repository)
    light = service.create("Main")

    with pytest.raises(ConcurrentStateChange):
        service.change_state(light.id, LightState.GREEN)

    assert repository.list_page(1000, 0).items[0].state is LightState.YELLOW


class DeletingRepository(InMemoryTrafficLightRepository):
    """Simulates another request deleting the light right after it is read."""

    def get(self, light_id: UUID) -> TrafficLight | None:
        light = super().get(light_id)
        self.delete(light_id)
        return light


@pytest.mark.parametrize(
    "action",
    [
        lambda service, light_id: service.change_state(light_id, LightState.GREEN),
        lambda service, light_id: service.rename(light_id, "New"),
    ],
)
def test_light_deleted_during_a_change_is_not_found(action) -> None:
    repository = DeletingRepository()
    service = TrafficLightService(repository)
    light = service.create("Main")

    with pytest.raises(TrafficLightNotFound):
        action(service, light.id)

    assert repository.list_page(1000, 0).items == []
