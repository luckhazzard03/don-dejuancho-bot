from app.chatbot.context import IncomingMessage
from app.domain.entities.event import MessageEvent
from app.domain.enums.message_type import MessageType
from app.domain.exceptions import AuthorizationError


class PersistedMessageValidator:
    """Valida mensajes contra su registro persistido."""

    @staticmethod
    def validate(
        event: MessageEvent,
        message: IncomingMessage,
    ) -> None:
        payload = event.payload

        if not isinstance(payload, dict):
            raise AuthorizationError("Contenido del mensaje invalido.")

        text = payload.get("text")
        action_id = payload.get("action_id")

        if not isinstance(text, str):
            raise AuthorizationError("Texto del mensaje invalido.")

        if action_id is not None and (
            not isinstance(action_id, str) or not action_id.strip()
        ):
            raise AuthorizationError("Accion del mensaje invalida.")

        if event.message_type == MessageType.TEXT:
            if action_id is not None or not text.strip():
                raise AuthorizationError("Mensaje de texto invalido.")

        elif event.message_type in {
            MessageType.INTERACTIVE,
            MessageType.BUTTON,
        }:
            if action_id is None:
                raise AuthorizationError("Mensaje interactivo invalido.")

        else:
            raise AuthorizationError("Tipo de mensaje no soportado.")

        if (
            event.restaurant_id != message.restaurant_id
            or event.sender_phone != message.sender
            or event.provider_message_id != message.provider_message_id
            or text != message.text
            or action_id != message.action_id
        ):
            raise AuthorizationError("El mensaje no coincide con su registro.")
