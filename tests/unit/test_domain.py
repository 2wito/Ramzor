"""Domain rules: valid colors, unique identity and the enforced color order."""

from dataclasses import FrozenInstanceError
from itertools import product
from uuid import UUID, uuid4

import pytest

from traffic_service.modules.traffic_lights.domain.errors import (
    InvalidStateTransition,
    TrafficLightError,
    TrafficLightNotFound,
)
from traffic_service.modules.traffic_lights.domain.models import (
    LightState,
    TrafficLight,
)

ALLOWED = [
    (LightState.RED, LightState.GREEN),
    (LightState.GREEN, LightState.YELLOW),
    (LightState.YELLOW, LightState.RED),
]
FORBIDDEN = [pair for pair in product(LightState, repeat=2) if pair not in ALLOWED]


def light_in(state: LightState) -> TrafficLight:
    return TrafficLight(id=uuid4(), state=state)


def test_supported_colors() -> None:
    assert {state.value for state in LightState} == {"red", "yellow", "green"}


@pytest.mark.parametrize("value", ["blue", "RED", "", None])
def test_unknown_color_is_rejected(value: object) -> None:
    with pytest.raises(ValueError):
        LightState(value)


def test_new_light_starts_red_with_unique_id() -> None:
    first, second = TrafficLight.create(), TrafficLight.create()

    assert first.state is LightState.RED
    assert isinstance(first.id, UUID)
    assert first.id != second.id


@pytest.mark.parametrize(("current", "target"), ALLOWED)
def test_allowed_transition(current: LightState, target: LightState) -> None:
    light = light_in(current)

    changed = light.change_state(target)

    assert changed == TrafficLight(id=light.id, state=target)
    assert light.state is current


@pytest.mark.parametrize(("current", "target"), FORBIDDEN)
def test_forbidden_transition(current: LightState, target: LightState) -> None:
    light = light_in(current)

    with pytest.raises(InvalidStateTransition) as error:
        light.change_state(target)

    assert (error.value.current, error.value.target) == (current, target)
    assert light.state is current


@pytest.mark.parametrize("target", ["blue", "green", None])
def test_change_state_rejects_raw_values(target: object) -> None:
    with pytest.raises(InvalidStateTransition):
        light_in(LightState.RED).change_state(target)


@pytest.mark.parametrize(
    ("light_id", "state"),
    [("not-a-uuid", LightState.RED), (uuid4(), "blue"), (uuid4(), "red")],
)
def test_light_cannot_hold_invalid_data(light_id: object, state: object) -> None:
    with pytest.raises(TypeError):
        TrafficLight(id=light_id, state=state)


def test_light_cannot_be_modified_directly() -> None:
    with pytest.raises(FrozenInstanceError):
        TrafficLight.create().state = LightState.GREEN


def test_not_found_error_carries_the_id() -> None:
    light_id = uuid4()
    error = TrafficLightNotFound(light_id)

    assert error.light_id == light_id
    assert str(light_id) in str(error)


def test_domain_errors_share_a_base_class() -> None:
    assert issubclass(TrafficLightNotFound, TrafficLightError)
    assert issubclass(InvalidStateTransition, TrafficLightError)
