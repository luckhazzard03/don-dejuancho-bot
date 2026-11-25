from datetime import datetime
from uuid import UUID

from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.schemas.base import RequestSchema, ResponseSchema
from app.schemas.commercial import PhoneOutput


class ConversationResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    phone: PhoneOutput
    customer_id: UUID | None
    cart_id: UUID | None
    assigned_user_id: UUID | None
    state: ConversationState
    status: ConversationStatus
    version: int
    last_message_at: datetime | None
    last_customer_message_at: datetime | None
    expires_at: datetime | None
    closed_at: datetime | None
    requires_human: bool
    can_automate: bool


class AssignStaffRequest(RequestSchema):
    assigned_user_id: UUID


class MessageEventResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    provider_message_id: str
    message_type: MessageType
    conversation_id: UUID | None
    status: EventStatus
    attempts: int
    provider_timestamp: datetime | None
    processed_at: datetime | None


class AutomationEventResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    event_type: str
    message_event_id: UUID | None
    aggregate_type: str | None
    aggregate_id: UUID | None
    status: EventStatus
    attempts: int
    max_attempts: int
    available_at: datetime
    processed_at: datetime | None


class NotificationResponse(ResponseSchema):
    id: UUID
    restaurant_id: UUID
    notification_type: NotificationType
    order_id: UUID | None
    automation_event_id: UUID | None
    provider_message_id: str | None
    status: NotificationStatus
    attempts: int
    max_attempts: int
    next_retry_at: datetime | None
    sent_at: datetime | None
    delivered_at: datetime | None
    read_at: datetime | None
