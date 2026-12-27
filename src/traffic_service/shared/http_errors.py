"""One JSON shape for every HTTP error, shared by all modules."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from .errors import StorageBusy, StorageError

logger = logging.getLogger(__name__)

MAX_REPORTED_PROBLEMS = 5
MAX_LOCATION_LENGTH = 100


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


def error_response(
    status: int, code: str, message: str, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    body = ErrorResponse(error=ErrorDetail(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def register_common_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(HTTPException, _handle_http_exception)
    app.add_exception_handler(StorageBusy, _handle_storage_busy)
    app.add_exception_handler(StorageError, _handle_storage_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)


def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    problems = exc.errors()
    parts = [_describe(problem) for problem in problems[:MAX_REPORTED_PROBLEMS]]
    if len(problems) > MAX_REPORTED_PROBLEMS:
        parts.append(f"and {len(problems) - MAX_REPORTED_PROBLEMS} more")
    message = "; ".join(parts)
    return error_response(422, "validation_error", message)


def _describe(error: dict) -> str:
    location = ".".join(str(part) for part in error["loc"])[:MAX_LOCATION_LENGTH]
    return f"{location}: {error['msg']}"


def _handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
    code = HTTPStatus(exc.status_code).name.lower()
    return error_response(exc.status_code, code, str(exc.detail), exc.headers)


def _handle_storage_busy(request: Request, _: StorageBusy) -> JSONResponse:
    logger.warning("Storage busy on %s", request.url.path)
    message = "The storage is busy, try again"
    return error_response(503, "storage_busy", message, {"Retry-After": "1"})


def _handle_storage_error(request: Request, exc: StorageError) -> JSONResponse:
    logger.error("Storage failure on %s", request.url.path, exc_info=exc)
    return _internal_error()


def _handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
    # The server logs the traceback itself, because the exception is re-raised.
    return _internal_error()


def _internal_error() -> JSONResponse:
    return error_response(500, "internal_error", "An internal error occurred")
