"""Composition root: the only place that chooses concrete adapters."""

from pathlib import Path

from fastapi import FastAPI

from .config import get_db_path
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
from .shared.sqlite import prepare_database


def create_app(db_path: Path | None = None) -> FastAPI:
    path = db_path or get_db_path()
    prepare_database(path)
    create_schema(path)
    service = TrafficLightService(SqliteTrafficLightRepository(path))

    app = FastAPI(title="Smart Traffic Lights")
    app.include_router(create_router(service))
    register_web_ui(app)
    register_common_error_handlers(app)
    register_traffic_light_error_handlers(app)
    return app
