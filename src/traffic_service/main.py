"""Composition root: the only place that chooses concrete adapters."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from .config import get_db_path, get_rate_limit
from .modules.traffic_lights.adapters.api.errors import (
    register_traffic_light_error_handlers,
)
from .modules.traffic_lights.adapters.api.routes import create_router
from .modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)
from .modules.traffic_lights.adapters.sqlite.schema import create_schema
from .modules.traffic_lights.adapters.web.routes import register_web_ui
from .modules.traffic_lights.application.service import TrafficLightService
from .shared.http_errors import register_common_error_handlers
from .shared.http_protection import add_http_protection
from .shared.sqlite import prepare_database
from .shared.write_queue import SqliteWriteQueue


def create_app(db_path: Path | None = None) -> FastAPI:
    path = db_path or get_db_path()
    rate_limit = get_rate_limit()
    prepare_database(path)
    create_schema(path)
    writes = SqliteWriteQueue(path)
    service = TrafficLightService(SqliteTrafficLightRepository(path, writes))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        writes.close()

    app = FastAPI(title="Smart Traffic Lights", lifespan=lifespan)
    app.include_router(create_router(service))
    register_web_ui(app)
    add_http_protection(app, rate_limit)
    register_common_error_handlers(app)
    register_traffic_light_error_handlers(app)
    return app
