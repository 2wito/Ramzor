"""Traffic light use cases."""

from uuid import UUID

from ..domain.errors import ConcurrentStateChange, TrafficLightNotFound
from ..domain.models import LightState, TrafficLight
from .ports import TrafficLightPage, TrafficLightRepository


class TrafficLightService:
    def __init__(self, repository: TrafficLightRepository) -> None:
        self._repository = repository

    def create(self) -> TrafficLight:
        light = TrafficLight.create()
        self._repository.add(light)
        return light

    def get(self, light_id: UUID) -> TrafficLight:
        light = self._repository.get(light_id)
        if light is None:
            raise TrafficLightNotFound(light_id)
        return light

    def list_page(self, limit: int, offset: int) -> TrafficLightPage:
        return self._repository.list_page(limit, offset)

    def change_state(self, light_id: UUID, target: LightState) -> TrafficLight:
        current = self.get(light_id)
        changed = current.change_state(target)
        if not self._repository.update(changed, expected_state=current.state):
            raise ConcurrentStateChange(light_id)
        return changed
