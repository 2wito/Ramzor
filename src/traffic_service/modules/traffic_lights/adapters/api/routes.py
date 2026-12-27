"""HTTP endpoints. They only translate between HTTP and the service."""

from uuid import UUID

from fastapi import APIRouter, status

from ...application.service import TrafficLightService
from ...domain.models import TrafficLight
from .schemas import ChangeStateRequest, TrafficLightResponse


def create_router(service: TrafficLightService) -> APIRouter:
    router = APIRouter(prefix="/traffic-lights", tags=["traffic lights"])

    @router.post(
        "", response_model=TrafficLightResponse, status_code=status.HTTP_201_CREATED
    )
    def create_traffic_light() -> TrafficLight:
        return service.create()

    @router.get("", response_model=list[TrafficLightResponse])
    def list_traffic_lights() -> list[TrafficLight]:
        return service.list_all()

    @router.get("/{light_id}", response_model=TrafficLightResponse)
    def get_traffic_light(light_id: UUID) -> TrafficLight:
        return service.get(light_id)

    @router.patch("/{light_id}/state", response_model=TrafficLightResponse)
    def change_traffic_light_state(
        light_id: UUID, body: ChangeStateRequest
    ) -> TrafficLight:
        return service.change_state(light_id, body.state)

    return router
