"""Request and response bodies."""

from uuid import UUID

from pydantic import BaseModel, ConfigDict

from ...domain.models import LightState


class ChangeStateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    state: LightState


class TrafficLightResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    state: LightState
