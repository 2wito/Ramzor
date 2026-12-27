"""Composition root: the only place that chooses concrete adapters."""

from pathlib import Path

from fastapi import FastAPI

from .config import get_db_path
from .modules.traffic_lights.adapters.api.routes import create_router
from .modules.traffic_lights.adapters.sqlite.repository import (
    SqliteTrafficLightRepository,
)
from .modules.traffic_lights.adapters.sqlite.schema import create_schema
from .modules.traffic_lights.application.service import TrafficLightService


def create_app(db_path: Path | None = None) -> FastAPI:
    path = db_path or get_db_path()
    create_schema(path)
    service = TrafficLightService(SqliteTrafficLightRepository(path))

    app = FastAPI(title="Smart Traffic Lights")
    app.include_router(create_router(service))
    return app
