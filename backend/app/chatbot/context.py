from dataclasses import dataclass
from uuid import UUID

from app.domain.value_objects import PhoneNumber


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """Mensaje entrante normalizado."""

    restaurant_id: UUID
    provider_message_id: str
    sender: PhoneNumber
    text: str = ""
    action_id: str | None = None

    def __post_init__(self) -> None:
        if not self.provider_message_id.strip():
            raise ValueError("Mensaje sin identificador.")

        if not isinstance(self.sender, PhoneNumber):
            raise TypeError("Remitente invalido.")

    @property
    def command(self) -> str:
        value = self.action_id or self.text
        return value.strip().casefold()
