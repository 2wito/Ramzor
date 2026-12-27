"""What the application needs from the outside world."""

from typing import Protocol
from uuid import UUID

from ..domain.models import LightState, TrafficLight


class TrafficLightRepository(Protocol):
    """Implementations raise StorageError when the storage itself fails."""

    def add(self, light: TrafficLight) -> None:
        """Store a new light, or raise StorageError if its ID already exists."""

    def get(self, light_id: UUID) -> TrafficLight | None:
        """Return the light, or None if it does not exist."""

    def list_all(self) -> list[TrafficLight]:
        """Return every light in creation order."""

    def update(self, light: TrafficLight, expected_state: LightState) -> bool:
        """Atomically save the light only if its stored state is still expected_state.

        Return whether it was saved.
        """
