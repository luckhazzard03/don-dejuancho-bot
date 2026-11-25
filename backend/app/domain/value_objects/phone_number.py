import re
from dataclasses import dataclass

from app.domain.exceptions.validation import ValidationError


@dataclass(frozen=True, slots=True)
class PhoneNumber:
    """Numero telefonico normalizado."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise ValidationError(
                "El numero telefonico debe ser texto.",
                field="phone",
            )

        phone = self.value.strip()

        phone = re.sub(r"[\s().-]", "", phone)

        if re.fullmatch(r"3[0-9]{9}", phone):
            phone = f"+57{phone}"

        elif re.fullmatch(r"573[0-9]{9}", phone):
            phone = f"+{phone}"

        elif phone.startswith("00"):
            phone = f"+{phone[2:]}"

        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", phone):
            raise ValidationError(
                "Numero telefonico invalido.",
                field="phone",
            )

        object.__setattr__(self, "value", phone)

    @classmethod
    def from_whatsapp(cls, sender: str) -> "PhoneNumber":
        if not isinstance(sender, str):
            raise ValidationError(
                "Remitente de WhatsApp invalido.",
                field="phone",
            )

        if not re.fullmatch(r"[1-9][0-9]{7,14}", sender):
            raise ValidationError(
                "Remitente de WhatsApp invalido.",
                field="phone",
            )

        return cls(f"+{sender}")

    @property
    def whatsapp_id(self) -> str:
        return self.value.removeprefix("+")

    def masked(self) -> str:
        return f"***{self.value[-4:]}"

    def __str__(self) -> str:
        return self.value
