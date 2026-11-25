from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.service_dependencies import EventServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.schemas.operations import (
    AutomationEventResponse,
    MessageEventResponse,
)

router = APIRouter(prefix="/events", tags=["Events"])

EventReader = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.EVENT_READ)),
]


@router.get(
    "/messages/{event_id}",
    response_model=MessageEventResponse,
)
def get_message(
    event_id: UUID,
    user: EventReader,
    service: EventServiceDep,
):
    return service.get_message(user.restaurant_id, event_id)


@router.get(
    "/automation/{event_id}",
    response_model=AutomationEventResponse,
)
def get_automation_event(
    event_id: UUID,
    user: EventReader,
    service: EventServiceDep,
):
    return service.get_automation_event(user.restaurant_id, event_id)
