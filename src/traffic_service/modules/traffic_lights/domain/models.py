"""Traffic light entity and the rules that protect it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import UUID, uuid4

from .errors import InvalidStateTransition


class LightState(StrEnum):
    RED = "red"
    YELLOW = "yellow"
    GREEN = "green"


NEXT_STATE = {
    LightState.RED: LightState.GREEN,
    LightState.GREEN: LightState.YELLOW,
    LightState.YELLOW: LightState.RED,
}


@dataclass(frozen=True, slots=True)
class TrafficLight:
    id: UUID
    state: LightState

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id must be a UUID")
        if not isinstance(self.state, LightState):
            raise TypeError("state must be a LightState")

    @classmethod
    def create(cls) -> TrafficLight:
        return cls(id=uuid4(), state=LightState.RED)

    def change_state(self, target: LightState) -> TrafficLight:
        """Return a copy in the target state, or raise if the order is broken."""
        if target is not NEXT_STATE[self.state]:
            raise InvalidStateTransition(self.state, target)
        return replace(self, state=target)
