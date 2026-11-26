from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.domain.enums.message_type import MessageType
from app.domain.value_objects import PhoneNumber
from app.integrations.whatsapp_receipt import WhatsAppReceipt


@dataclass(frozen=True, slots=True)
class WhatsAppMessage:
    """Mensaje normalizado recibido desde Meta."""

    provider_message_id: str
    sender: PhoneNumber
    message_type: MessageType
    text: str
    action_id: str | None
    provider_timestamp: datetime

    @property
    def payload(self) -> dict[str, Any]:
        return {
            "text": self.text,
            "action_id": self.action_id,
        }


class WhatsAppNormalizer:
    """Adaptador del formato WhatsApp al dominio."""

    def __init__(
        self,
        phone_number_id: str,
        business_account_id: str,
    ) -> None:
        if not phone_number_id or not business_account_id:
            raise ValueError("Identificadores de Meta requeridos.")

        self._phone_number_id = phone_number_id
        self._business_account_id = business_account_id

    def normalize(
        self,
        payload: dict[str, Any],
    ) -> tuple[WhatsAppMessage, ...]:
        if payload.get("object") != "whatsapp_business_account":
            raise ValueError("Objeto de webhook invalido.")

        messages = []

        for entry in payload.get("entry", []):
            if entry.get("id") != self._business_account_id:
                raise ValueError("Cuenta comercial no autorizada.")

            for change in entry.get("changes", []):
                if change.get("field") != "messages":
                    continue

                value = change["value"]
                metadata = value.get("metadata", {})

                if metadata.get("phone_number_id") != self._phone_number_id:
                    raise ValueError("Numero emisor no autorizado.")

                for raw in value.get("messages", []):
                    message = self._normalize_message(raw)

                    if message is not None:
                        messages.append(message)

        return tuple(messages)

    def normalize_receipts(
        self,
        payload: dict[str, Any],
    ) -> tuple[WhatsAppReceipt, ...]:
        if payload.get("object") != "whatsapp_business_account":
            raise ValueError("Objeto de webhook invalido.")

        receipts = []

        for entry in payload.get("entry", []):
            if entry.get("id") != self._business_account_id:
                raise ValueError("Cuenta comercial no autorizada.")

            for change in entry.get("changes", []):
                if change.get("field") != "messages":
                    continue

                value = change["value"]

                if (
                    value.get("metadata", {}).get("phone_number_id")
                    != self._phone_number_id
                ):
                    raise ValueError("Numero emisor no autorizado.")

                for raw in value.get("statuses", []):
                    receipt = WhatsAppReceipt.from_payload(raw)

                    if receipt is not None:
                        receipts.append(receipt)

        return tuple(receipts)

    @staticmethod
    def _normalize_message(
        raw: dict[str, Any],
    ) -> WhatsAppMessage | None:
        raw_type = raw.get("type")
        action_id = None
        text = ""

        if raw_type == "text":
            message_type = MessageType.TEXT
            text = raw["text"]["body"]

            if not isinstance(text, str) or not text.strip():
                raise ValueError("Mensaje de texto invalido.")

        elif raw_type == "interactive":
            message_type = MessageType.INTERACTIVE
            interactive = raw["interactive"]
            reply_type = interactive.get("type")

            if reply_type not in {"button_reply", "list_reply"}:
                return None

            reply = interactive[reply_type]
            action_id = reply["id"]
            text = reply.get("title", "")

        elif raw_type == "button":
            message_type = MessageType.BUTTON
            action_id = raw["button"]["payload"]
            text = raw["button"].get("text", "")

        else:
            return None

        if not isinstance(text, str):
            raise TypeError("Contenido de mensaje invalido.")

        if message_type != MessageType.TEXT and (
            not isinstance(action_id, str) or not action_id.strip()
        ):
            raise ValueError("Accion interactiva invalida.")

        identifier = raw["id"]

        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("Identificador de mensaje invalido.")

        timestamp = datetime.fromtimestamp(
            int(raw["timestamp"]),
            tz=UTC,
        )

        return WhatsAppMessage(
            provider_message_id=identifier,
            sender=PhoneNumber.from_whatsapp(raw["from"]),
            message_type=message_type,
            text=text,
            action_id=action_id,
            provider_timestamp=timestamp,
        )
