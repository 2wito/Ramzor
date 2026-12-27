"""What the application needs from the outside world."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from ..domain.models import LightState, TrafficLight


@dataclass(frozen=True, slots=True)
class TrafficLightPage:
    items: list[TrafficLight]
    total: int


class TrafficLightRepository(Protocol):
    """Implementations raise StorageError when the storage itself fails."""

    def add(self, light: TrafficLight) -> None:
        """Store a new light, or raise StorageError if its ID already exists."""

    def get(self, light_id: UUID) -> TrafficLight | None:
        """Return the light, or None if it does not exist."""

    def list_page(self, limit: int, offset: int) -> TrafficLightPage:
        """Return some of the lights in creation order, and how many exist."""

    def update(self, light: TrafficLight, expected_state: LightState) -> bool:
        """Atomically save the state only if the stored one is still expected_state.

        Return whether it was saved.
        """

    def rename(self, light_id: UUID, name: str) -> bool:
        """Save only the name. Return False if the light does not exist."""

    def delete(self, light_id: UUID) -> bool:
        """Remove the light for good. Return False if it does not exist."""
