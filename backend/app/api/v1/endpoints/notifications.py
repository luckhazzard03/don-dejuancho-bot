from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.service_dependencies import NotificationServiceDep
from app.api.staff_dependencies import RequireStaffPermissions
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.schemas.operations import NotificationResponse

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)

NotificationReader = Annotated[
    User,
    Depends(RequireStaffPermissions(Permission.NOTIFICATION_READ)),
]


@router.get(
    "/{notification_id}",
    response_model=NotificationResponse,
)
def get_notification(
    notification_id: UUID,
    user: NotificationReader,
    service: NotificationServiceDep,
):
    return service.get_notification(user.restaurant_id, notification_id)
