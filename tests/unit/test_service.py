"""Use cases, tested without a database or HTTP."""

from uuid import UUID, uuid4

import pytest

from tests.fakes import InMemoryTrafficLightRepository
from traffic_service.modules.traffic_lights.application.service import (
    TrafficLightService,
)
from traffic_service.modules.traffic_lights.domain.errors import (
    ConcurrentStateChange,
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
    light = service.create()

    assert light.state is LightState.RED
    assert repository.get(light.id) == light


def test_get_returns_the_requested_light(service) -> None:
    service.create()
    wanted = service.create()

    assert service.get(wanted.id) == wanted


def test_get_unknown_light_fails(service) -> None:
    missing_id = uuid4()

    with pytest.raises(TrafficLightNotFound) as error:
        service.get(missing_id)

    assert error.value.light_id == missing_id


def test_list_is_empty_at_first(service) -> None:
    assert service.list_page(1000, 0).items == []


def test_list_returns_every_light(service) -> None:
    created = [service.create(), service.create()]

    assert service.list_page(1000, 0).items == created


def test_change_state_runs_the_full_cycle(service, repository) -> None:
    light_id = service.create().id

    for state in (LightState.GREEN, LightState.YELLOW, LightState.RED):
        assert service.change_state(light_id, state).state is state
        assert repository.get(light_id).state is state


def test_change_state_leaves_other_lights_alone(service) -> None:
    changed, other = service.create(), service.create()

    service.change_state(changed.id, LightState.GREEN)

    assert service.get(other.id) == other


def test_forbidden_change_is_not_saved(service, repository) -> None:
    light = service.create()

    with pytest.raises(InvalidStateTransition):
        service.change_state(light.id, LightState.YELLOW)

    assert repository.get(light.id) == light


def test_change_state_of_unknown_light_fails(service, repository) -> None:
    with pytest.raises(TrafficLightNotFound):
        service.change_state(uuid4(), LightState.GREEN)

    assert repository.list_page(1000, 0).items == []


class RacingRepository(InMemoryTrafficLightRepository):
    """Simulates another request changing the light right after it is read."""

    def get(self, light_id: UUID) -> TrafficLight | None:
        light = super().get(light_id)
        self._lights[light_id] = TrafficLight(id=light_id, state=LightState.YELLOW)
        return light


def test_concurrent_change_is_not_overwritten() -> None:
    repository = RacingRepository()
    service = TrafficLightService(repository)
    light = service.create()

    with pytest.raises(ConcurrentStateChange):
        service.change_state(light.id, LightState.GREEN)

    assert repository.list_page(1000, 0).items[0].state is LightState.YELLOW
