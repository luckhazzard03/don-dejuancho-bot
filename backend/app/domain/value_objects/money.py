from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from app.domain.exceptions.validation import ValidationError


@dataclass(frozen=True, slots=True)
class Money:
    """Valor monetario inmutable."""

    amount: Decimal
    currency: str = "COP"

    def __post_init__(self) -> None:
        try:
            amount = Decimal(str(self.amount))

            if not amount.is_finite():
                raise InvalidOperation

            if amount < 0:
                raise ValidationError(
                    "El valor monetario no puede ser negativo.",
                    field="amount",
                )

            amount = amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )

        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValidationError(
                "Valor monetario invalido.",
                field="amount",
            ) from exc

        if amount > Decimal("999999999999.99"):
            raise ValidationError(
                "El valor supera el limite monetario.",
                field="amount",
            )

        currency = self.currency.strip().upper()

        if currency != "COP":
            raise ValidationError(
                "La moneda debe ser COP.",
                field="currency",
            )

        object.__setattr__(self, "amount", amount)
        object.__setattr__(self, "currency", currency)

    @classmethod
    def zero(cls) -> "Money":
        return cls(Decimal("0.00"))

    def _validate_currency(self, other: "Money") -> None:
        if self.currency != other.currency:
            raise ValidationError(
                "Las monedas deben coincidir.",
                field="currency",
            )

    def __add__(self, other: "Money") -> "Money":
        if not isinstance(other, Money):
            return NotImplemented

        self._validate_currency(other)

        return Money(
            self.amount + other.amount,
            self.currency,
        )

    def __sub__(self, other: "Money") -> "Money":
        if not isinstance(other, Money):
            return NotImplemented

        self._validate_currency(other)

        return Money(
            self.amount - other.amount,
            self.currency,
        )

    def __mul__(self, quantity: int) -> "Money":
        if isinstance(quantity, bool) or not isinstance(quantity, int):
            raise ValidationError(
                "La cantidad debe ser un numero entero.",
                field="quantity",
            )

        if quantity < 0:
            raise ValidationError(
                "La cantidad no puede ser negativa.",
                field="quantity",
            )

        return Money(
            self.amount * quantity,
            self.currency,
        )

    def __rmul__(self, quantity: int) -> "Money":
        return self * quantity

    def is_zero(self) -> bool:
        return self.amount == Decimal("0.00")

    def __str__(self) -> str:
        formatted = f"{self.amount:,.2f}".translate(str.maketrans(",.", ".,"))

        return f"${formatted} {self.currency}"
