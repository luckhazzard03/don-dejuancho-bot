from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.service_dependencies import ConversationServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.schemas.operations import (
    AssignStaffRequest,
    ConversationResponse,
)

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"],
)

ConversationReader = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.CONVERSATION_READ)),
]

ConversationHandoff = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.CONVERSATION_HANDOFF)),
]

ConversationAssigner = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.CONVERSATION_ASSIGN)),
]

ConversationResumer = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.CONVERSATION_RESUME)),
]

ConversationResetter = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.CONVERSATION_RESET)),
]


@router.get("", response_model=list[ConversationResponse])
def list_conversations(
    user: ConversationReader,
    service: ConversationServiceDep,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return service.list_conversations(
        user.restaurant_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{conversation_id}",
    response_model=ConversationResponse,
)
def get_conversation(
    conversation_id: UUID,
    user: ConversationReader,
    service: ConversationServiceDep,
):
    return service.get_conversation(user.restaurant_id, conversation_id)


@router.post(
    "/{conversation_id}/handoff",
    response_model=ConversationResponse,
)
def request_handoff(
    conversation_id: UUID,
    user: ConversationHandoff,
    service: ConversationServiceDep,
):
    return service.staff_handoff(
        user.restaurant_id,
        conversation_id,
        user.id,
    )


@router.put(
    "/{conversation_id}/assign",
    response_model=ConversationResponse,
)
def assign_staff(
    conversation_id: UUID,
    payload: AssignStaffRequest,
    user: ConversationAssigner,
    service: ConversationServiceDep,
):
    return service.assign_staff(
        user.restaurant_id,
        conversation_id,
        user.id,
        payload.assigned_user_id,
    )


@router.post(
    "/{conversation_id}/resume",
    response_model=ConversationResponse,
)
def resume_automation(
    conversation_id: UUID,
    user: ConversationResumer,
    service: ConversationServiceDep,
):
    return service.resume_automation(
        user.restaurant_id,
        conversation_id,
        user.id,
    )


@router.post(
    "/{conversation_id}/reset",
    response_model=ConversationResponse,
)
def reset_conversation(
    conversation_id: UUID,
    user: ConversationResetter,
    service: ConversationServiceDep,
):
    return service.reset(
        user.restaurant_id,
        conversation_id,
        user.id,
    )
