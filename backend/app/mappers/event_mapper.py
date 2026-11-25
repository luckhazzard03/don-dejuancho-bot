from copy import deepcopy
from datetime import datetime
from json import dumps
from typing import Any

from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.enums.notification_status import NotificationStatus
from app.domain.enums.notification_type import NotificationType
from app.domain.exceptions import ValidationError
from app.domain.value_objects import PhoneNumber
from app.mappers.base_mapper import BaseMapper
from app.models.event import AutomationEvent as AutomationEventModel
from app.models.event import MessageEvent as MessageEventModel
from app.models.event import NotificationDelivery as NotificationDeliveryModel


class EventMappingValidator:
    """Validaciones comunes para la persistencia de eventos."""

    @staticmethod
    def copy_payload(payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ValidationError("El payload debe ser un diccionario.")

        try:
            dumps(payload, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValidationError("El payload debe ser compatible con JSON.") from exc

        return deepcopy(payload)

    @staticmethod
    def validate_attempts(
        attempts: int,
        max_attempts: int | None = None,
    ) -> None:
        if isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0:
            raise ValidationError("Numero de intentos invalido.")

        if max_attempts is not None and (
            isinstance(max_attempts, bool)
            or not isinstance(max_attempts, int)
            or max_attempts < 1
            or attempts > max_attempts
        ):
            raise ValidationError("Limite de intentos invalido.")

    @staticmethod
    def validate_dates(*values: datetime | None) -> None:
        for value in values:
            if value is not None and (
                not isinstance(value, datetime) or value.utcoffset() is None
            ):
                raise ValidationError("Las fechas requieren zona horaria.")

    @staticmethod
    def validate_key(value: str, max_length: int) -> None:
        if not isinstance(value, str) or not value.strip() or len(value) > max_length:
            raise ValidationError("Identificador de evento invalido.")


class MessageEventMapper(BaseMapper[MessageEvent, MessageEventModel]):
    """Transformacion de mensajes entrantes."""

    @staticmethod
    def _validate(entity: MessageEvent) -> None:
        EventMappingValidator.validate_key(entity.provider_message_id, 255)
        EventMappingValidator.validate_attempts(entity.attempts)
        EventMappingValidator.validate_dates(
            entity.provider_timestamp,
            entity.processed_at,
        )

        if not isinstance(entity.status, EventStatus):
            raise ValidationError("Estado de evento invalido.")

        if not isinstance(entity.message_type, MessageType):
            raise ValidationError("Tipo de mensaje invalido.")

    def to_domain(self, model: MessageEventModel) -> MessageEvent:
        entity = MessageEvent(
            id=model.id,
            restaurant_id=model.restaurant_id,
            provider_message_id=model.provider_message_id,
            sender_phone=PhoneNumber(model.sender_phone),
            message_type=model.message_type,
            payload=EventMappingValidator.copy_payload(model.payload),
            conversation_id=model.conversation_id,
            status=model.status,
            attempts=model.attempts,
            provider_timestamp=model.provider_timestamp,
            processed_at=model.processed_at,
            last_error=model.last_error,
        )

        self._validate(entity)
        return entity

    def to_model(self, entity: MessageEvent) -> MessageEventModel:
        self._validate(entity)

        return MessageEventModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            provider_message_id=entity.provider_message_id,
            sender_phone=entity.sender_phone.value,
            message_type=entity.message_type,
            payload=EventMappingValidator.copy_payload(entity.payload),
            conversation_id=entity.conversation_id,
            status=entity.status,
            attempts=entity.attempts,
            provider_timestamp=entity.provider_timestamp,
            processed_at=entity.processed_at,
            last_error=entity.last_error,
        )

    def update_model(
        self,
        entity: MessageEvent,
        model: MessageEventModel,
    ) -> MessageEventModel:
        self._validate(entity)

        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.provider_message_id != model.provider_message_id
            or entity.sender_phone.value != model.sender_phone
            or entity.message_type != model.message_type
            or entity.provider_timestamp != model.provider_timestamp
            or entity.payload != model.payload
        ):
            raise ValidationError("No se puede modificar el mensaje original.")

        if model.conversation_id not in {None, entity.conversation_id}:
            raise ValidationError("El mensaje pertenece a otra conversacion.")

        model.conversation_id = entity.conversation_id
        model.status = entity.status
        model.attempts = entity.attempts
        model.processed_at = entity.processed_at
        model.last_error = entity.last_error

        return model


class AutomationEventMapper(BaseMapper[AutomationEvent, AutomationEventModel]):
    """Transformacion de eventos de automatizacion."""

    @staticmethod
    def _validate(entity: AutomationEvent) -> None:
        EventMappingValidator.validate_key(entity.idempotency_key, 150)
        EventMappingValidator.validate_key(entity.event_type, 100)
        EventMappingValidator.validate_attempts(entity.attempts, entity.max_attempts)
        EventMappingValidator.validate_dates(
            entity.available_at,
            entity.locked_at,
            entity.processed_at,
        )

        if entity.available_at is None:
            raise ValidationError("El evento requiere fecha disponible.")

        if not isinstance(entity.status, EventStatus):
            raise ValidationError("Estado de automatizacion invalido.")

    def to_domain(
        self,
        model: AutomationEventModel,
    ) -> AutomationEvent:
        entity = AutomationEvent(
            id=model.id,
            restaurant_id=model.restaurant_id,
            event_type=model.event_type,
            idempotency_key=model.idempotency_key,
            payload=EventMappingValidator.copy_payload(model.payload),
            message_event_id=model.message_event_id,
            aggregate_type=model.aggregate_type,
            aggregate_id=model.aggregate_id,
            status=model.status,
            attempts=model.attempts,
            max_attempts=model.max_attempts,
            available_at=model.available_at,
            locked_at=model.locked_at,
            locked_by=model.locked_by,
            lock_token=model.lock_token,
            processed_at=model.processed_at,
            last_error=model.last_error,
        )

        self._validate(entity)
        return entity

    def to_model(
        self,
        entity: AutomationEvent,
    ) -> AutomationEventModel:
        self._validate(entity)

        return AutomationEventModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            event_type=entity.event_type,
            idempotency_key=entity.idempotency_key,
            payload=EventMappingValidator.copy_payload(entity.payload),
            message_event_id=entity.message_event_id,
            aggregate_type=entity.aggregate_type,
            aggregate_id=entity.aggregate_id,
            status=entity.status,
            attempts=entity.attempts,
            max_attempts=entity.max_attempts,
            available_at=entity.available_at,
            locked_at=entity.locked_at,
            locked_by=entity.locked_by,
            lock_token=entity.lock_token,
            processed_at=entity.processed_at,
            last_error=entity.last_error,
        )

    def update_model(
        self,
        entity: AutomationEvent,
        model: AutomationEventModel,
    ) -> AutomationEventModel:
        self._validate(entity)

        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.event_type != model.event_type
            or entity.idempotency_key != model.idempotency_key
            or entity.message_event_id != model.message_event_id
            or entity.aggregate_type != model.aggregate_type
            or entity.aggregate_id != model.aggregate_id
            or entity.payload != model.payload
        ):
            raise ValidationError("No se puede modificar el evento original.")

        model.status = entity.status
        model.attempts = entity.attempts
        model.max_attempts = entity.max_attempts
        model.available_at = entity.available_at
        model.locked_at = entity.locked_at
        model.locked_by = entity.locked_by
        model.lock_token = entity.lock_token
        model.processed_at = entity.processed_at
        model.last_error = entity.last_error

        return model


class NotificationDeliveryMapper(
    BaseMapper[NotificationDelivery, NotificationDeliveryModel]
):
    """Transformacion de notificaciones salientes."""

    @staticmethod
    def _validate(entity: NotificationDelivery) -> None:
        EventMappingValidator.validate_key(entity.idempotency_key, 150)
        EventMappingValidator.validate_attempts(entity.attempts, entity.max_attempts)
        EventMappingValidator.validate_dates(
            entity.next_retry_at,
            entity.locked_at,
            entity.sent_at,
            entity.delivered_at,
            entity.read_at,
        )

        if entity.provider_message_id is not None:
            EventMappingValidator.validate_key(entity.provider_message_id, 255)

        if not isinstance(entity.status, NotificationStatus):
            raise ValidationError("Estado de notificacion invalido.")

        if not isinstance(entity.notification_type, NotificationType):
            raise ValidationError("Tipo de notificacion invalido.")

    def to_domain(
        self,
        model: NotificationDeliveryModel,
    ) -> NotificationDelivery:
        entity = NotificationDelivery(
            id=model.id,
            restaurant_id=model.restaurant_id,
            notification_type=model.notification_type,
            recipient_phone=PhoneNumber(model.recipient_phone),
            idempotency_key=model.idempotency_key,
            payload=EventMappingValidator.copy_payload(model.payload),
            automation_event_id=model.automation_event_id,
            order_id=model.order_id,
            provider_message_id=model.provider_message_id,
            status=model.status,
            attempts=model.attempts,
            max_attempts=model.max_attempts,
            next_retry_at=model.next_retry_at,
            locked_at=model.locked_at,
            lock_token=model.lock_token,
            sent_at=model.sent_at,
            delivered_at=model.delivered_at,
            read_at=model.read_at,
            last_error=model.last_error,
        )

        self._validate(entity)
        return entity

    def to_model(
        self,
        entity: NotificationDelivery,
    ) -> NotificationDeliveryModel:
        self._validate(entity)

        return NotificationDeliveryModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            notification_type=entity.notification_type,
            recipient_phone=entity.recipient_phone.value,
            idempotency_key=entity.idempotency_key,
            payload=EventMappingValidator.copy_payload(entity.payload),
            automation_event_id=entity.automation_event_id,
            order_id=entity.order_id,
            provider_message_id=entity.provider_message_id,
            status=entity.status,
            attempts=entity.attempts,
            max_attempts=entity.max_attempts,
            next_retry_at=entity.next_retry_at,
            locked_at=entity.locked_at,
            lock_token=entity.lock_token,
            sent_at=entity.sent_at,
            delivered_at=entity.delivered_at,
            read_at=entity.read_at,
            last_error=entity.last_error,
        )

    def update_model(
        self,
        entity: NotificationDelivery,
        model: NotificationDeliveryModel,
    ) -> NotificationDeliveryModel:
        self._validate(entity)

        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.notification_type != model.notification_type
            or entity.recipient_phone.value != model.recipient_phone
            or entity.idempotency_key != model.idempotency_key
            or entity.automation_event_id != model.automation_event_id
            or entity.order_id != model.order_id
            or entity.payload != model.payload
        ):
            raise ValidationError("No se puede modificar la notificacion original.")

        if model.provider_message_id not in {
            None,
            entity.provider_message_id,
        }:
            raise ValidationError(
                "No se puede reemplazar el identificador del proveedor."
            )

        model.provider_message_id = entity.provider_message_id
        model.status = entity.status
        model.attempts = entity.attempts
        model.max_attempts = entity.max_attempts
        model.next_retry_at = entity.next_retry_at
        model.locked_at = entity.locked_at
        model.lock_token = entity.lock_token
        model.sent_at = entity.sent_at
        model.delivered_at = entity.delivered_at
        model.read_at = entity.read_at
        model.last_error = entity.last_error

        return model
