"""Traffic light entity and the rules that protect it."""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace
from enum import StrEnum
from uuid import UUID, uuid4

from .errors import InvalidName, InvalidStateTransition

MAX_NAME_LENGTH = 50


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
    name: str
    state: LightState

    def __post_init__(self) -> None:
        if not isinstance(self.id, UUID):
            raise TypeError("id must be a UUID")
        if not isinstance(self.state, LightState):
            raise TypeError("state must be a LightState")
        if clean_name(self.name) != self.name:
            raise InvalidName(MAX_NAME_LENGTH)

    @classmethod
    def create(cls, name: str) -> TrafficLight:
        return cls(id=uuid4(), name=clean_name(name), state=LightState.RED)

    def rename(self, name: str) -> TrafficLight:
        return replace(self, name=clean_name(name))

    def change_state(self, target: LightState) -> TrafficLight:
        """Return a copy in the target state, or raise if the order is broken."""
        if target is not NEXT_STATE[self.state]:
            raise InvalidStateTransition(self.state, target)
        return replace(self, state=target)


def clean_name(raw: str) -> str:
    """Return the name without surrounding spaces, or raise if it is not valid."""
    name = raw.strip() if isinstance(raw, str) else ""
    kinds = [unicodedata.category(character) for character in name]
    has_visible = any(kind[0] not in "CZ" for kind in kinds)
    has_forbidden = any(kind in ("Cc", "Cs", "Zl", "Zp") for kind in kinds)
    if len(name) > MAX_NAME_LENGTH or not has_visible or has_forbidden:
        raise InvalidName(MAX_NAME_LENGTH)
    return name
