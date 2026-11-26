from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class WhatsAppReceipt:
    """Confirmacion de entrega emitida por Meta."""

    provider_message_id: str
    status: str
    timestamp: datetime

    @classmethod
    def from_payload(
        cls,
        payload: dict[str, Any],
    ) -> "WhatsAppReceipt | None":
        status = payload.get("status")

        if status not in {
            "sent",
            "delivered",
            "read",
            "failed",
        }:
            return None

        identifier = payload["id"]

        if (
            not isinstance(identifier, str)
            or not identifier.strip()
            or len(identifier) > 255
        ):
            raise ValueError("Identificador externo invalido.")

        return cls(
            provider_message_id=identifier,
            status=status,
            timestamp=datetime.fromtimestamp(
                int(payload["timestamp"]),
                tz=UTC,
            ),
        )
