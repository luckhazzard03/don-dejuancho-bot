from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ChatbotProcessRequest(BaseModel):
    """Solicitud interna de procesamiento."""

    model_config = ConfigDict(extra="forbid")

    restaurant_id: UUID
    event_id: UUID
    lock_token: UUID


class ChatbotProcessResponse(BaseModel):
    """Confirmacion de procesamiento."""

    event_id: UUID
    status: str = "processed"
