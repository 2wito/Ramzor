"""Request and response bodies."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from ...domain.models import LightState


class NameRequest(BaseModel):
    """Used to create and to rename. The domain decides which names are valid."""

    model_config = ConfigDict(extra="forbid")

    name: str


class ChangeStateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: LightState


class TrafficLightResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    state: LightState


class TrafficLightPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[TrafficLightResponse]
    total: int
