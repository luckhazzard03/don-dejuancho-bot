from fastapi import APIRouter, HTTPException

from app.api.dependencies import UnitOfWorkDep
from app.api.security_dependencies import InternalAuthDep
from app.chatbot.message_processor import MessageProcessor
from app.domain.enums.event_status import EventStatus
from app.schemas.chatbot import (
    ChatbotProcessRequest,
    ChatbotProcessResponse,
)
from app.services.event_service import EventService

router = APIRouter(
    prefix="/chatbot",
    tags=["Chatbot Internal"],
)


@router.post(
    "/process",
    response_model=ChatbotProcessResponse,
)
def process_chatbot(
    payload: ChatbotProcessRequest,
    uow: UnitOfWorkDep,
    _auth: InternalAuthDep,
) -> ChatbotProcessResponse:
    events = EventService(uow)

    event = events.get_automation_event(
        payload.restaurant_id,
        payload.event_id,
    )

    if (
        event.restaurant_id != payload.restaurant_id
        or event.event_type != "message.received"
        or event.status != EventStatus.PROCESSING
        or event.lock_token != payload.lock_token
    ):
        raise HTTPException(
            status_code=409,
            detail="Evento no disponible para procesamiento.",
        )

    processor = MessageProcessor(uow)
    processor(event)

    return ChatbotProcessResponse(
        event_id=event.id,
    )
