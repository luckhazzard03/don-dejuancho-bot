from dataclasses import replace
from json import dumps
from typing import Any

from app.domain.entities.conversation import ConversationSession
from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import PhoneNumber
from app.mappers.base_mapper import BaseMapper
from app.models.conversation import (
    ConversationSession as ConversationSessionModel,
)


class ConversationMapper(BaseMapper[ConversationSession, ConversationSessionModel]):
    """Transformacion entre dominio y persistencia de conversaciones."""

    @staticmethod
    def _validate_context(context: dict[str, Any]) -> None:
        if not isinstance(context, dict):
            raise ValidationError("El contexto debe ser un diccionario.")

        try:
            dumps(context, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValidationError("El contexto debe ser compatible con JSON.") from exc

    def to_domain(
        self,
        model: ConversationSessionModel,
    ) -> ConversationSession:
        self._validate_context(model.context)

        return ConversationSession(
            id=model.id,
            restaurant_id=model.restaurant_id,
            phone=PhoneNumber(model.phone),
            customer_id=model.customer_id,
            cart_id=model.cart_id,
            assigned_user_id=model.assigned_user_id,
            state=model.state,
            status=model.status,
            version=model.version,
            last_message_at=model.last_message_at,
            last_customer_message_at=model.last_customer_message_at,
            expires_at=model.expires_at,
            closed_at=model.closed_at,
            _context=model.context,
        )

    def to_model(
        self,
        entity: ConversationSession,
    ) -> ConversationSessionModel:
        entity = replace(entity)
        context = entity.context

        self._validate_context(context)

        return ConversationSessionModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            phone=entity.phone.value,
            customer_id=entity.customer_id,
            cart_id=entity.cart_id,
            assigned_user_id=entity.assigned_user_id,
            state=entity.state,
            status=entity.status,
            version=entity.version,
            context=context,
            last_message_at=entity.last_message_at,
            last_customer_message_at=entity.last_customer_message_at,
            expires_at=entity.expires_at,
            closed_at=entity.closed_at,
        )

    def update_model(
        self,
        entity: ConversationSession,
        model: ConversationSessionModel,
    ) -> ConversationSessionModel:
        entity = replace(entity)

        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.phone.value != model.phone
        ):
            raise ValidationError(
                "No se puede modificar la identidad de la conversacion."
            )

        if entity.version != model.version:
            raise ConflictError(
                "La conversacion fue modificada por otro proceso.",
                code="CONVERSATION_VERSION_CONFLICT",
            )

        if model.customer_id not in {None, entity.customer_id}:
            raise ValidationError(
                "No se puede reemplazar el cliente de la conversacion."
            )

        context = entity.context
        self._validate_context(context)

        current = self.to_domain(model)

        if current.is_terminal and entity != current:
            raise ConflictError(
                "No se puede modificar una conversacion cerrada.",
                code="CONVERSATION_CLOSED",
            )

        model.customer_id = entity.customer_id
        model.cart_id = entity.cart_id
        model.assigned_user_id = entity.assigned_user_id
        model.state = entity.state
        model.status = entity.status
        model.context = context
        model.last_message_at = entity.last_message_at
        model.last_customer_message_at = entity.last_customer_message_at
        model.expires_at = entity.expires_at
        model.closed_at = entity.closed_at

        return model
