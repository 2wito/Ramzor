"""Traffic light use cases."""

from uuid import UUID

from ..domain.errors import ConcurrentStateChange, TrafficLightNotFound
from ..domain.models import LightState, TrafficLight
from .ports import TrafficLightPage, TrafficLightRepository


class TrafficLightService:
    def __init__(self, repository: TrafficLightRepository) -> None:
        self._repository = repository

    def create(self, name: str) -> TrafficLight:
        light = TrafficLight.create(name)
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
            self.get(light_id)  # raises if the light was deleted in the meantime
            raise ConcurrentStateChange(light_id)
        return changed

    def rename(self, light_id: UUID, name: str) -> TrafficLight:
        renamed = self.get(light_id).rename(name)
        if not self._repository.rename(light_id, renamed.name):
            raise TrafficLightNotFound(light_id)
        return self.get(light_id)

    def delete(self, light_id: UUID) -> None:
        if not self._repository.delete(light_id):
            raise TrafficLightNotFound(light_id)
