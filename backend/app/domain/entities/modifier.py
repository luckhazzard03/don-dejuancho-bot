from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import Money


@dataclass(slots=True)
class Modifier:
    """Adicional asociado a un grupo."""

    id: UUID
    restaurant_id: UUID
    group_id: UUID
    name: str
    extra_price: Money
    active: bool = True
    available: bool = True

    def __post_init__(self) -> None:
        self.name = self.name.strip()

        if not self.name or len(self.name) > 100:
            raise ValidationError(
                "Nombre del adicional invalido.",
                field="name",
            )

        if not isinstance(self.extra_price, Money):
            raise ValidationError(
                "Precio del adicional invalido.",
                field="extra_price",
            )

    @property
    def is_selectable(self) -> bool:
        return self.active and self.available

    def ensure_selectable(self) -> None:
        if not self.is_selectable:
            raise ConflictError(
                "El adicional no esta disponible.",
                code="MODIFIER_UNAVAILABLE",
            )

    def change_price(self, price: Money) -> None:
        if not isinstance(price, Money):
            raise ValidationError(
                "Precio del adicional invalido.",
                field="extra_price",
            )

        self.extra_price = price

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def mark_available(self) -> None:
        self.available = True

    def mark_unavailable(self) -> None:
        self.available = False

    def calculate_total(self, quantity: int) -> Money:
        self.ensure_selectable()

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValidationError(
                "Cantidad de adicionales invalida.",
                field="quantity",
            )

        return self.extra_price * quantity


@dataclass(slots=True)
class ModifierGroup:
    """Grupo de adicionales con restricciones."""

    id: UUID
    restaurant_id: UUID
    name: str
    min_select: int = 0
    max_select: int = 1
    active: bool = True

    def __post_init__(self) -> None:
        self.name = self.name.strip()

        if not self.name or len(self.name) > 100:
            raise ValidationError(
                "Nombre del grupo invalido.",
                field="name",
            )

        self.change_limits(
            self.min_select,
            self.max_select,
        )

    def change_limits(
        self,
        min_select: int,
        max_select: int,
    ) -> None:
        if (
            isinstance(min_select, bool)
            or isinstance(max_select, bool)
            or not isinstance(min_select, int)
            or not isinstance(max_select, int)
            or min_select < 0
            or max_select < min_select
        ):
            raise ValidationError(
                "Limites de seleccion invalidos.",
                field="selection_limits",
            )

        self.min_select = min_select
        self.max_select = max_select

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    @property
    def is_required(self) -> bool:
        return self.active and self.min_select > 0

    def validate_selection(self, quantity: int) -> None:
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 0:
            raise ValidationError(
                "Cantidad de seleccion invalida.",
                field="quantity",
            )

        if not self.active:
            raise ConflictError(
                "El grupo de adicionales esta inactivo.",
                code="MODIFIER_GROUP_INACTIVE",
            )

        if not self.min_select <= quantity <= self.max_select:
            raise ValidationError(
                "Cantidad de adicionales fuera del limite.",
                field="quantity",
                details={
                    "minimum": self.min_select,
                    "maximum": self.max_select,
                    "selected": quantity,
                },
            )
