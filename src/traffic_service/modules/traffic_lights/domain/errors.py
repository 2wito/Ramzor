"""Business errors raised by the traffic lights domain."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID

if TYPE_CHECKING:
    from .models import LightState


class TrafficLightError(Exception):
    """Base class for every traffic light business error."""


class TrafficLightNotFound(TrafficLightError):
    def __init__(self, light_id: UUID) -> None:
        self.light_id = light_id
        super().__init__(f"Traffic light {light_id} was not found")


class InvalidStateTransition(TrafficLightError):
    def __init__(self, current: LightState, target: LightState) -> None:
        self.current = current
        self.target = target
        super().__init__(f"Cannot change state from {current} to {target}")


class ConcurrentStateChange(TrafficLightError):
    def __init__(self, light_id: UUID) -> None:
        self.light_id = light_id
        super().__init__(f"Traffic light {light_id} was changed by another request")
