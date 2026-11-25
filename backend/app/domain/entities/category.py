from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ValidationError


@dataclass(slots=True)
class Category:
    """Categoria del catalogo de productos."""

    id: UUID
    restaurant_id: UUID
    name: str
    description: str | None = None
    sort_order: int = 0
    active: bool = True

    def __post_init__(self) -> None:
        self.rename(self.name)
        self.change_sort_order(self.sort_order)

    def rename(self, name: str) -> None:
        name = name.strip()

        if not name or len(name) > 100:
            raise ValidationError(
                "Nombre de categoria invalido.",
                field="name",
            )

        self.name = name

    def change_sort_order(self, sort_order: int) -> None:
        if (
            isinstance(sort_order, bool)
            or not isinstance(sort_order, int)
            or sort_order < 0
        ):
            raise ValidationError(
                "El orden debe ser un entero no negativo.",
                field="sort_order",
            )

        self.sort_order = sort_order

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def is_visible(self) -> bool:
        return self.active
