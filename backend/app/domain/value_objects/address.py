from dataclasses import dataclass

from app.domain.exceptions.validation import ValidationError


@dataclass(frozen=True, slots=True)
class Address:
    """Direccion de entrega inmutable."""

    address: str
    neighborhood: str
    city: str = "Bogotá"
    instructions: str | None = None

    def __post_init__(self) -> None:
        address = self._normalize_required(
            self.address,
            "address",
            5,
            300,
        )

        neighborhood = self._normalize_required(
            self.neighborhood,
            "neighborhood",
            2,
            100,
        )

        city = self._normalize_required(
            self.city,
            "city",
            2,
            100,
        )

        instructions = self.instructions

        if instructions is not None:
            if not isinstance(instructions, str):
                raise ValidationError(
                    "Las instrucciones deben ser texto.",
                    field="instructions",
                )

            instructions = instructions.strip() or None

            if instructions and len(instructions) > 500:
                raise ValidationError(
                    "Las instrucciones son demasiado extensas.",
                    field="instructions",
                )

        object.__setattr__(self, "address", address)
        object.__setattr__(self, "neighborhood", neighborhood)
        object.__setattr__(self, "city", city)
        object.__setattr__(self, "instructions", instructions)

    @staticmethod
    def _normalize_required(
        value: str,
        field: str,
        min_length: int,
        max_length: int,
    ) -> str:
        if not isinstance(value, str):
            raise ValidationError(
                "El campo debe ser texto.",
                field=field,
            )

        normalized = " ".join(value.split())

        if not min_length <= len(normalized) <= max_length:
            raise ValidationError(
                f"Longitud invalida para {field}.",
                field=field,
            )

        return normalized

    @property
    def full_address(self) -> str:
        return f"{self.address}, {self.neighborhood}, {self.city}"

    def to_dict(self) -> dict[str, str | None]:
        return {
            "address": self.address,
            "neighborhood": self.neighborhood,
            "city": self.city,
            "instructions": self.instructions,
        }

    def __str__(self) -> str:
        return self.full_address
