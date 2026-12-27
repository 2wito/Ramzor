"""In-memory test doubles for the application ports."""

from dataclasses import replace
from uuid import UUID

from traffic_service.modules.traffic_lights.application.ports import TrafficLightPage
from traffic_service.modules.traffic_lights.domain.models import (
    LightState,
    TrafficLight,
)
from traffic_service.shared.errors import StorageError


class InMemoryTrafficLightRepository:
    def __init__(self) -> None:
        self._lights: dict[UUID, TrafficLight] = {}

    def add(self, light: TrafficLight) -> None:
        if light.id in self._lights:
            raise StorageError(f"Duplicate traffic light ID: {light.id}")
        self._lights[light.id] = light

    def get(self, light_id: UUID) -> TrafficLight | None:
        return self._lights.get(light_id)

    def list_page(self, limit: int, offset: int) -> TrafficLightPage:
        lights = list(self._lights.values())
        return TrafficLightPage(lights[offset : offset + limit], len(lights))

    def update(self, light: TrafficLight, expected_state: LightState) -> bool:
        stored = self._lights.get(light.id)
        if stored is None or stored.state is not expected_state:
            return False
        self._lights[light.id] = replace(stored, state=light.state)
        return True

    def rename(self, light_id: UUID, name: str) -> bool:
        if light_id not in self._lights:
            return False
        self._lights[light_id] = replace(self._lights[light_id], name=name)
        return True

    def delete(self, light_id: UUID) -> bool:
        return self._lights.pop(light_id, None) is not None
