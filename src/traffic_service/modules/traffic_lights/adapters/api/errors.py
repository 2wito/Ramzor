"""Translation of traffic light business errors to HTTP."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from .....shared.http_errors import error_response
from ...domain.errors import (
    ConcurrentStateChange,
    InvalidName,
    InvalidStateTransition,
    TrafficLightError,
    TrafficLightNotFound,
)

HTTP_ERRORS: dict[type[TrafficLightError], tuple[int, str]] = {
    TrafficLightNotFound: (status.HTTP_404_NOT_FOUND, "traffic_light_not_found"),
    InvalidName: (status.HTTP_422_UNPROCESSABLE_CONTENT, "invalid_name"),
    InvalidStateTransition: (status.HTTP_409_CONFLICT, "invalid_state_transition"),
    ConcurrentStateChange: (status.HTTP_409_CONFLICT, "concurrent_state_change"),
}


def register_traffic_light_error_handlers(app: FastAPI) -> None:
    for error_type in HTTP_ERRORS:
        app.add_exception_handler(error_type, _handle_traffic_light_error)


def _handle_traffic_light_error(_: Request, exc: TrafficLightError) -> JSONResponse:
    http_status, code = HTTP_ERRORS[type(exc)]
    return error_response(http_status, code, str(exc))
