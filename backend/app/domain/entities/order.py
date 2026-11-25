from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.domain.entities.cart import Cart, validate_quantity
from app.domain.entities.customer import Customer
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.sales_channel import SalesChannel
from app.domain.exceptions import (
    ConflictError,
    InvalidStateTransitionError,
    ValidationError,
)
from app.domain.value_objects import Address, Money, PhoneNumber


@dataclass(frozen=True, slots=True)
class OrderItemModifier:
    """Adicional definitivo del pedido."""

    id: UUID
    modifier_id: UUID
    modifier_name: str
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
    def line_total(self) -> Money:
        return self.unit_price * self.quantity


@dataclass(frozen=True, slots=True)
class OrderItem:
    """Producto definitivo del pedido."""

    id: UUID
    product_id: UUID
    product_name: str
    unit_price: Money
    quantity: int
    modifiers: tuple[OrderItemModifier, ...] = ()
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
            total = total + modifier.line_total

        return total

    @property
    def line_total(self) -> Money:
        return (self.unit_price + self.modifiers_total) * self.quantity


@dataclass(frozen=True, slots=True)
class OrderStatusChange:
    """Registro de una transicion de estado."""

    previous_status: OrderStatus | None
    new_status: OrderStatus
    actor_type: str
    source: str
    changed_by_user_id: UUID | None = None
    reason: str | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __post_init__(self) -> None:
        if self.actor_type not in {
            "customer",
            "staff",
            "system",
        }:
            raise ValidationError(
                "Tipo de actor invalido.",
                field="actor_type",
            )

        if self.actor_type == "staff":
            if self.changed_by_user_id is None:
                raise ValidationError(
                    "Debe identificarse al empleado.",
                    field="changed_by_user_id",
                )

        elif self.changed_by_user_id is not None:
            raise ValidationError(
                "El actor no corresponde a un empleado.",
                field="changed_by_user_id",
            )

        if self.previous_status == self.new_status:
            raise ValidationError(
                "Los estados deben ser diferentes.",
                field="new_status",
            )

        if not self.source.strip() or len(self.source) > 30:
            raise ValidationError(
                "Origen de la operacion invalido.",
                field="source",
            )


@dataclass(slots=True)
class Order:
    """Entidad principal del pedido."""

    id: UUID
    restaurant_id: UUID
    customer_id: UUID
    order_number: str
    customer_name: str
    customer_phone: PhoneNumber
    sales_channel: SalesChannel
    fulfillment_type: FulfillmentType
    cart_id: UUID | None = None
    delivery_address: Address | None = None
    delivery_fee: Money = field(default_factory=Money.zero)
    discount: Money = field(default_factory=Money.zero)
    status: OrderStatus = OrderStatus.PENDING
    notes: str | None = None

    accepted_at: datetime | None = None
    preparing_at: datetime | None = None
    ready_at: datetime | None = None
    dispatched_at: datetime | None = None
    delivered_at: datetime | None = None
    cancelled_at: datetime | None = None
    cancellation_reason: str | None = None

    _items: tuple[OrderItem, ...] = field(
        default_factory=tuple,
        repr=False,
    )

    _history: list[OrderStatusChange] = field(
        default_factory=list,
        repr=False,
    )

    def __post_init__(self) -> None:
        self._items = tuple(self._items)
        self._history = list(self._history)

        if not self._items:
            raise ValidationError(
                "El pedido debe contener productos.",
                field="items",
            )

        if not self.order_number.strip() or len(self.order_number) > 40:
            raise ValidationError(
                "Numero de pedido invalido.",
                field="order_number",
            )

        if not self.customer_name.strip() or len(self.customer_name) > 150:
            raise ValidationError(
                "Nombre del cliente invalido.",
                field="customer_name",
            )

        if not isinstance(self.customer_phone, PhoneNumber):
            raise ValidationError(
                "Telefono del cliente invalido.",
                field="customer_phone",
            )

        if not isinstance(self.delivery_fee, Money):
            raise ValidationError(
                "Costo de domicilio invalido.",
                field="delivery_fee",
            )

        if not isinstance(self.discount, Money):
            raise ValidationError(
                "Descuento invalido.",
                field="discount",
            )

        if self.fulfillment_type == FulfillmentType.DELIVERY:
            if not isinstance(self.delivery_address, Address):
                raise ValidationError(
                    "El domicilio requiere una direccion.",
                    field="delivery_address",
                )

        else:
            if not self.delivery_fee.is_zero():
                raise ValidationError(
                    "El pedido no requiere costo de domicilio.",
                    field="delivery_fee",
                )

            if self.delivery_address is not None:
                raise ValidationError(
                    "El pedido no requiere direccion.",
                    field="delivery_address",
                )

        if self.discount.amount > self.subtotal.amount:
            raise ValidationError(
                "El descuento supera el subtotal.",
                field="discount",
            )

        item_ids = [item.id for item in self._items]

        if len(item_ids) != len(set(item_ids)):
            raise ValidationError(
                "Existen productos con identificadores duplicados.",
                field="items",
            )

        # Comprueba el limite monetario desde la creacion.
        _ = self.total

    @property
    def items(self) -> tuple[OrderItem, ...]:
        return self._items

    @property
    def history(self) -> tuple[OrderStatusChange, ...]:
        return tuple(self._history)

    @property
    def subtotal(self) -> Money:
        total = Money.zero()

        for item in self._items:
            total = total + item.line_total

        return total

    @property
    def total(self) -> Money:
        return self.subtotal + self.delivery_fee - self.discount

    @property
    def total_quantity(self) -> int:
        return sum(item.quantity for item in self._items)

    @property
    def requires_delivery(self) -> bool:
        return self.fulfillment_type == FulfillmentType.DELIVERY

    @property
    def is_terminal(self) -> bool:
        return self.status in {
            OrderStatus.DELIVERED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
        }

    @property
    def can_customer_cancel(self) -> bool:
        return self.status in {
            OrderStatus.PENDING,
            OrderStatus.ACCEPTED,
        }

    @classmethod
    def from_cart(
        cls,
        cart: Cart,
        customer: Customer,
        order_number: str,
        fulfillment_type: FulfillmentType,
        sales_channel: SalesChannel = SalesChannel.WHATSAPP,
        delivery_address: Address | None = None,
        delivery_fee: Money | None = None,
        discount: Money | None = None,
    ) -> "Order":
        cart.ensure_checkout_allowed()
        customer.ensure_active()

        if not customer.can_place_order:
            raise ValidationError(
                "El cliente debe registrar su nombre.",
                field="customer_name",
            )

        if (
            cart.customer_id != customer.id
            or cart.restaurant_id != customer.restaurant_id
        ):
            raise ConflictError(
                "El carrito no pertenece al cliente.",
                code="CART_OWNERSHIP_ERROR",
            )

        items = tuple(
            OrderItem(
                id=uuid4(),
                product_id=item.product_id,
                product_name=item.product_name,
                unit_price=item.unit_price,
                quantity=item.quantity,
                notes=item.notes,
                modifiers=tuple(
                    OrderItemModifier(
                        id=uuid4(),
                        modifier_id=modifier.modifier_id,
                        modifier_name=modifier.name,
                        unit_price=modifier.unit_price,
                        quantity=modifier.quantity,
                    )
                    for modifier in item.modifiers
                ),
            )
            for item in cart.items
        )

        order = cls(
            id=uuid4(),
            restaurant_id=cart.restaurant_id,
            customer_id=customer.id,
            cart_id=cart.id,
            order_number=order_number,
            customer_name=customer.full_name or "",
            customer_phone=customer.phone,
            sales_channel=sales_channel,
            fulfillment_type=fulfillment_type,
            delivery_address=delivery_address,
            delivery_fee=(delivery_fee if delivery_fee is not None else Money.zero()),
            discount=(discount if discount is not None else Money.zero()),
            notes=cart.notes,
            _items=items,
        )

        order._history.append(
            OrderStatusChange(
                previous_status=None,
                new_status=OrderStatus.PENDING,
                actor_type="system",
                source=sales_channel.value,
            )
        )

        return order

    def allowed_transitions(self) -> frozenset[OrderStatus]:
        transitions = {
            OrderStatus.PENDING: {
                OrderStatus.ACCEPTED,
                OrderStatus.CANCELLED,
                OrderStatus.REJECTED,
            },
            OrderStatus.ACCEPTED: {
                OrderStatus.PREPARING,
                OrderStatus.CANCELLED,
            },
            OrderStatus.PREPARING: {
                OrderStatus.READY,
            },
            OrderStatus.READY: {
                OrderStatus.DISPATCHED
                if self.requires_delivery
                else OrderStatus.DELIVERED,
            },
            OrderStatus.DISPATCHED: {
                OrderStatus.DELIVERED,
            },
        }

        return frozenset(transitions.get(self.status, set()))

    def transition_to(
        self,
        target: OrderStatus,
        *,
        actor_type: str,
        source: str,
        changed_by_user_id: UUID | None = None,
        reason: str | None = None,
    ) -> OrderStatusChange:
        if not isinstance(target, OrderStatus):
            raise ValidationError(
                "Estado del pedido invalido.",
                field="status",
            )

        if target not in self.allowed_transitions():
            raise InvalidStateTransitionError(
                self.status.value,
                target.value,
            )

        if actor_type == "customer" and (
            target != OrderStatus.CANCELLED or not self.can_customer_cancel
        ):
            raise ConflictError(
                "El cliente no puede realizar esta operacion.",
                code="CUSTOMER_TRANSITION_NOT_ALLOWED",
            )

        if target in {
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
        }:
            if not isinstance(reason, str) or not reason.strip():
                raise ValidationError(
                    "Debe indicar el motivo.",
                    field="reason",
                )

            reason = reason.strip()

        now = datetime.now(UTC)

        change = OrderStatusChange(
            previous_status=self.status,
            new_status=target,
            actor_type=actor_type,
            source=source,
            changed_by_user_id=changed_by_user_id,
            reason=reason,
            created_at=now,
        )

        timestamps = {
            OrderStatus.ACCEPTED: "accepted_at",
            OrderStatus.PREPARING: "preparing_at",
            OrderStatus.READY: "ready_at",
            OrderStatus.DISPATCHED: "dispatched_at",
            OrderStatus.DELIVERED: "delivered_at",
            OrderStatus.CANCELLED: "cancelled_at",
        }

        timestamp_field = timestamps.get(target)

        if timestamp_field is not None:
            setattr(self, timestamp_field, now)

        if target == OrderStatus.CANCELLED:
            self.cancellation_reason = reason

        self.status = target
        self._history.append(change)

        return change

    def cancel_by_customer(
        self,
        reason: str,
    ) -> OrderStatusChange:
        return self.transition_to(
            OrderStatus.CANCELLED,
            actor_type="customer",
            source="whatsapp",
            reason=reason,
        )
