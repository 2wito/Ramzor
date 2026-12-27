"""HTTP endpoints. They only translate between HTTP and the service."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from .....shared.http_errors import ErrorResponse
from ...application.ports import TrafficLightPage
from ...application.service import TrafficLightService
from ...domain.models import TrafficLight
from .schemas import (
    ChangeStateRequest,
    NameRequest,
    TrafficLightPageResponse,
    TrafficLightResponse,
)

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 100
MAX_OFFSET = 10**9

Limit = Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)]
Offset = Annotated[int, Query(ge=0, le=MAX_OFFSET)]

NOT_FOUND = {404: {"model": ErrorResponse, "description": "Unknown traffic light"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "State change not allowed"}}
INVALID = {422: {"model": ErrorResponse, "description": "Invalid input"}}


def create_router(service: TrafficLightService) -> APIRouter:
    router = APIRouter(prefix="/traffic-lights", tags=["traffic lights"])

    @router.post(
        "",
        response_model=TrafficLightResponse,
        status_code=status.HTTP_201_CREATED,
        responses=INVALID,
    )
    def create_traffic_light(body: NameRequest) -> TrafficLight:
        return service.create(body.name)

    @router.get("", response_model=TrafficLightPageResponse, responses=INVALID)
    def list_traffic_lights(
        limit: Limit = DEFAULT_PAGE_SIZE, offset: Offset = 0
    ) -> TrafficLightPage:
        return service.list_page(limit, offset)

    @router.get(
        "/{light_id}",
        response_model=TrafficLightResponse,
        responses=NOT_FOUND | INVALID,
    )
    def get_traffic_light(light_id: UUID) -> TrafficLight:
        return service.get(light_id)

    @router.patch(
        "/{light_id}/state",
        response_model=TrafficLightResponse,
        responses=NOT_FOUND | CONFLICT | INVALID,
    )
    def change_traffic_light_state(
        light_id: UUID, body: ChangeStateRequest
    ) -> TrafficLight:
        return service.change_state(light_id, body.state)

    @router.patch(
        "/{light_id}/name",
        response_model=TrafficLightResponse,
        responses=NOT_FOUND | INVALID,
    )
    def rename_traffic_light(light_id: UUID, body: NameRequest) -> TrafficLight:
        return service.rename(light_id, body.name)

    @router.delete(
        "/{light_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        responses=NOT_FOUND | INVALID,
    )
    def delete_traffic_light(light_id: UUID) -> None:
        service.delete(light_id)

    return router
