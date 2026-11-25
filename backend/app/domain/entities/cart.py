from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.domain.entities.modifier import Modifier
from app.domain.entities.product import Product
from app.domain.enums.cart_status import CartStatus
from app.domain.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects import Money


def validate_quantity(quantity: int) -> None:
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
        raise ValidationError(
            "La cantidad debe ser un entero positivo.",
            field="quantity",
        )


@dataclass(frozen=True, slots=True)
class CartItemModifier:
    """Adicional seleccionado por unidad de producto."""

    id: UUID
    modifier_id: UUID
    name: str
    unit_price: Money
    quantity: int = 1

    def __post_init__(self) -> None:
        validate_quantity(self.quantity)

        if not isinstance(self.unit_price, Money):
            raise ValidationError(
                "Precio del adicional invalido.",
                field="unit_price",
            )

    @property
    def total(self) -> Money:
        return self.unit_price * self.quantity


@dataclass(frozen=True, slots=True)
class CartItem:
    """Producto seleccionado dentro del carrito."""

    id: UUID
    product_id: UUID
    product_name: str
    unit_price: Money
    quantity: int = 1
    modifiers: tuple[CartItemModifier, ...] = ()
    notes: str | None = None

    def __post_init__(self) -> None:
        validate_quantity(self.quantity)

        if not isinstance(self.unit_price, Money):
            raise ValidationError(
                "Precio del producto invalido.",
                field="unit_price",
            )

        object.__setattr__(
            self,
            "modifiers",
            tuple(self.modifiers),
        )

        modifier_ids = [modifier.modifier_id for modifier in self.modifiers]

        if len(modifier_ids) != len(set(modifier_ids)):
            raise ValidationError(
                "Existen adicionales duplicados.",
                field="modifiers",
            )

    @property
    def modifiers_total(self) -> Money:
        total = Money.zero()

        for modifier in self.modifiers:
            total = total + modifier.total

        return total

    @property
    def unit_total(self) -> Money:
        return self.unit_price + self.modifiers_total

    @property
    def subtotal(self) -> Money:
        return self.unit_total * self.quantity


@dataclass(slots=True)
class Cart:
    """Entidad principal del carrito de compras."""

    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    status: CartStatus = CartStatus.ACTIVE
    expires_at: datetime | None = None
    notes: str | None = None

    _items: list[CartItem] = field(
        default_factory=list,
        repr=False,
    )

    def __post_init__(self) -> None:
        self._items = list(self._items)

        if self.expires_at is not None and self.expires_at.utcoffset() is None:
            raise ValidationError(
                "La fecha debe incluir zona horaria.",
                field="expires_at",
            )

        item_ids = [item.id for item in self._items]

        if len(item_ids) != len(set(item_ids)):
            raise ValidationError(
                "Existen identificadores duplicados.",
                field="items",
            )

    @property
    def items(self) -> tuple[CartItem, ...]:
        return tuple(self._items)

    @property
    def is_empty(self) -> bool:
        return not self._items

    @property
    def total_quantity(self) -> int:
        return sum(item.quantity for item in self._items)

    @property
    def subtotal(self) -> Money:
        total = Money.zero()

        for item in self._items:
            total = total + item.subtotal

        return total

    def is_expired(self) -> bool:
        if self.status == CartStatus.EXPIRED:
            return True

        if self.expires_at is None:
            return False

        return datetime.now(UTC) >= self.expires_at

    def ensure_active(self) -> None:
        if self.status != CartStatus.ACTIVE:
            raise ConflictError(
                "El carrito no se encuentra activo.",
                code="CART_NOT_ACTIVE",
            )

        if self.is_expired():
            raise ConflictError(
                "El carrito ha expirado.",
                code="CART_EXPIRED",
            )

    def get_item(self, item_id: UUID) -> CartItem:
        for item in self._items:
            if item.id == item_id:
                return item

        raise NotFoundError(
            "Producto del carrito",
            str(item_id),
        )

    def add_product(
        self,
        product: Product,
        quantity: int = 1,
        modifiers: tuple[tuple[Modifier, int], ...] = (),
        notes: str | None = None,
    ) -> CartItem:
        self.ensure_active()
        validate_quantity(quantity)
        product.ensure_sellable()

        if product.restaurant_id != self.restaurant_id:
            raise ValidationError(
                "El producto no pertenece al restaurante.",
                field="product_id",
            )

        selected_modifiers = []

        for modifier, modifier_quantity in modifiers:
            validate_quantity(modifier_quantity)
            modifier.ensure_selectable()

            if modifier.restaurant_id != self.restaurant_id:
                raise ValidationError(
                    "El adicional no pertenece al restaurante.",
                    field="modifier_id",
                )

            selected_modifiers.append(
                CartItemModifier(
                    id=uuid4(),
                    modifier_id=modifier.id,
                    name=modifier.name,
                    unit_price=modifier.extra_price,
                    quantity=modifier_quantity,
                )
            )

        item = CartItem(
            id=uuid4(),
            product_id=product.id,
            product_name=product.name,
            unit_price=product.price,
            quantity=quantity,
            modifiers=tuple(selected_modifiers),
            notes=notes,
        )

        self._items.append(item)

        return item

    def change_quantity(
        self,
        item_id: UUID,
        quantity: int,
    ) -> CartItem:
        self.ensure_active()
        validate_quantity(quantity)

        item = self.get_item(item_id)

        updated_item = replace(
            item,
            quantity=quantity,
        )

        index = self._items.index(item)
        self._items[index] = updated_item

        return updated_item

    def remove_item(self, item_id: UUID) -> None:
        self.ensure_active()

        item = self.get_item(item_id)
        self._items.remove(item)

    def clear(self) -> None:
        self.ensure_active()
        self._items.clear()

    def calculate_total(
        self,
        delivery_fee: Money | None = None,
        discount: Money | None = None,
    ) -> Money:
        delivery_fee = delivery_fee if delivery_fee is not None else Money.zero()

        discount = discount if discount is not None else Money.zero()

        subtotal = self.subtotal

        if discount.amount > subtotal.amount:
            raise ValidationError(
                "El descuento supera el subtotal.",
                field="discount",
            )

        return subtotal + delivery_fee - discount

    def ensure_checkout_allowed(self) -> None:
        self.ensure_active()

        if self.is_empty:
            raise ConflictError(
                "No se puede confirmar un carrito vacio.",
                code="CART_EMPTY",
            )

    def mark_converted(self) -> None:
        self.ensure_checkout_allowed()
        self.status = CartStatus.CONVERTED

    def cancel(self) -> None:
        self.ensure_active()
        self.status = CartStatus.CANCELLED

    def abandon(self) -> None:
        self.ensure_active()
        self.status = CartStatus.ABANDONED

    def expire(self) -> None:
        if self.status != CartStatus.ACTIVE:
            raise ConflictError(
                "El carrito no se encuentra activo.",
                code="CART_NOT_ACTIVE",
            )

        if not self.is_expired():
            raise ConflictError(
                "El carrito aun no ha expirado.",
                code="CART_NOT_EXPIRED",
            )

        self.status = CartStatus.EXPIRED
