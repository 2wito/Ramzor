"""One JSON shape for every HTTP error, shared by all modules."""

import logging
from collections.abc import Mapping
from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from .errors import StorageError

logger = logging.getLogger(__name__)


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
    app.add_exception_handler(StorageError, _handle_storage_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)


def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    message = "; ".join(_describe(error) for error in exc.errors())
    return error_response(422, "validation_error", message)


def _describe(error: dict) -> str:
    location = ".".join(str(part) for part in error["loc"])
    return f"{location}: {error['msg']}"


def _handle_http_exception(_: Request, exc: HTTPException) -> JSONResponse:
    code = HTTPStatus(exc.status_code).name.lower()
    return error_response(exc.status_code, code, str(exc.detail), exc.headers)


def _handle_storage_error(request: Request, exc: StorageError) -> JSONResponse:
    logger.error("Storage failure on %s", request.url.path, exc_info=exc)
    return _internal_error()


def _handle_unexpected_error(_: Request, __: Exception) -> JSONResponse:
    # The server logs the traceback itself, because the exception is re-raised.
    return _internal_error()


def _internal_error() -> JSONResponse:
    return error_response(500, "internal_error", "An internal error occurred")
