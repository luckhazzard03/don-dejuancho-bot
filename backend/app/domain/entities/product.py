from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import Money


@dataclass(slots=True)
class Product:
    """Producto comercializable del restaurante."""

    id: UUID
    restaurant_id: UUID
    category_id: UUID
    name: str
    price: Money
    description: str | None = None
    image_url: str | None = None
    active: bool = True
    available: bool = True
    price_verified: bool = False

    def __post_init__(self) -> None:
        self.rename(self.name)

        if not isinstance(self.price, Money):
            raise ValidationError(
                "El precio debe ser un objeto Money.",
                field="price",
            )

        if self.price_verified and self.price.is_zero():
            raise ValidationError(
                "El precio verificado debe ser mayor a cero.",
                field="price",
            )

    def rename(self, name: str) -> None:
        name = name.strip()

        if not name or len(name) > 150:
            raise ValidationError(
                "Nombre de producto invalido.",
                field="name",
            )

        self.name = name

    def change_price(self, price: Money) -> None:
        if not isinstance(price, Money):
            raise ValidationError(
                "Precio invalido.",
                field="price",
            )

        if self.price != price:
            self.price = price
            self.price_verified = False

    def verify_price(self) -> None:
        if self.price.is_zero():
            raise ValidationError(
                "El precio debe ser mayor a cero.",
                field="price",
            )

        self.price_verified = True

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def mark_available(self) -> None:
        self.available = True

    def mark_unavailable(self) -> None:
        self.available = False

    @property
    def is_sellable(self) -> bool:
        return (
            self.active
            and self.available
            and self.price_verified
            and not self.price.is_zero()
        )

    def ensure_sellable(self) -> None:
        if not self.is_sellable:
            raise ConflictError(
                "El producto no esta disponible para la venta.",
                code="PRODUCT_NOT_SELLABLE",
            )

    def calculate_total(self, quantity: int) -> Money:
        self.ensure_sellable()

        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValidationError(
                "La cantidad debe ser un entero positivo.",
                field="quantity",
            )

        return self.price * quantity
