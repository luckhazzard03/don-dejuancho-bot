from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin
from app.db.types import enum_type
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.sales_channel import SalesChannel


class Order(UUIDMixin, TimestampMixin, Base):
    """Pedido comercial realizado por un cliente."""

    __tablename__ = "orders"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "cart_id"],
            ["carts.restaurant_id", "carts.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_orders_restaurant_id",
        ),
        UniqueConstraint(
            "restaurant_id",
            "order_number",
            name="uq_orders_restaurant_number",
        ),
        UniqueConstraint(
            "cart_id",
            name="uq_orders_cart_id",
        ),
        CheckConstraint(
            "subtotal >= 0",
            name="subtotal_non_negative",
        ),
        CheckConstraint(
            "delivery_fee >= 0",
            name="delivery_fee_non_negative",
        ),
        CheckConstraint(
            "discount >= 0 AND discount <= subtotal",
            name="discount_valid",
        ),
        CheckConstraint(
            "total = subtotal + delivery_fee - discount",
            name="total_valid",
        ),
        CheckConstraint(
            "fulfillment_type != 'delivery' OR "
            "(delivery_address IS NOT NULL AND "
            "length(trim(delivery_address)) > 0)",
            name="delivery_address_required",
        ),
        CheckConstraint(
            "fulfillment_type = 'delivery' OR delivery_fee = 0",
            name="delivery_fee_valid",
        ),
        Index(
            "ix_orders_restaurant_status_created",
            "restaurant_id",
            "status",
            "created_at",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    cart_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    order_number: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
    )

    status: Mapped[OrderStatus] = mapped_column(
        enum_type(OrderStatus, "order_status"),
        default=OrderStatus.PENDING,
        server_default=OrderStatus.PENDING.value,
        nullable=False,
    )

    sales_channel: Mapped[SalesChannel] = mapped_column(
        enum_type(SalesChannel, "sales_channel"),
        nullable=False,
    )

    fulfillment_type: Mapped[FulfillmentType] = mapped_column(
        enum_type(FulfillmentType, "fulfillment_type"),
        nullable=False,
    )

    customer_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    customer_phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    delivery_address: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    delivery_neighborhood: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    delivery_city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    delivery_instructions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="COP",
        server_default="COP",
        nullable=False,
    )

    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        server_default="0",
        nullable=False,
    )

    discount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        server_default="0",
        nullable=False,
    )

    total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    preparing_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    ready_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    dispatched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    cancellation_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def can_customer_cancel(self) -> bool:
        """Determina si el cliente puede solicitar cancelación."""

        return self.status in {
            OrderStatus.PENDING,
            OrderStatus.ACCEPTED,
        }

    def is_terminal(self) -> bool:
        """Determina si el pedido alcanzó un estado final."""

        return self.status in {
            OrderStatus.DELIVERED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
        }

    def __repr__(self) -> str:
        return f"Order(id={self.id}, number={self.order_number}, status={self.status})"


class OrderItem(UUIDMixin, TimestampMixin, Base):
    """Producto comprado con información histórica."""

    __tablename__ = "order_items"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "product_id"],
            ["products.restaurant_id", "products.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_order_items_restaurant_id",
        ),
        CheckConstraint(
            "quantity > 0",
            name="quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="unit_price_non_negative",
        ),
        CheckConstraint(
            "modifiers_total >= 0",
            name="modifiers_total_non_negative",
        ),
        CheckConstraint(
            "line_total = (unit_price + modifiers_total) * quantity",
            name="line_total_valid",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    order_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    product_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    product_name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    modifiers_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        server_default="0",
        nullable=False,
    )

    line_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def calculate_total(self) -> Decimal:
        """Calcula el valor total de la línea."""

        return (self.unit_price + self.modifiers_total) * self.quantity


class OrderItemModifier(UUIDMixin, TimestampMixin, Base):
    """Adicional comprado con su precio histórico."""

    __tablename__ = "order_item_modifiers"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "order_item_id"],
            ["order_items.restaurant_id", "order_items.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "modifier_id"],
            ["modifiers.restaurant_id", "modifiers.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "order_item_id",
            "modifier_id",
            name="uq_order_item_modifier",
        ),
        CheckConstraint(
            "quantity > 0",
            name="quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="unit_price_non_negative",
        ),
        CheckConstraint(
            "line_total = unit_price * quantity",
            name="line_total_valid",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    order_item_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    modifier_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    modifier_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    unit_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    line_total: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    def calculate_total(self) -> Decimal:
        return self.unit_price * self.quantity


class OrderStatusHistory(UUIDMixin, Base):
    """Registro de cambios de estado de un pedido."""

    __tablename__ = "order_status_history"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "changed_by_user_id"],
            ["users.restaurant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "previous_status IS NULL OR previous_status != new_status",
            name="status_changed",
        ),
        CheckConstraint(
            "actor_type IN ('customer', 'staff', 'system')",
            name="actor_type_valid",
        ),
        CheckConstraint(
            "(actor_type = 'staff' AND "
            "changed_by_user_id IS NOT NULL) OR "
            "(actor_type != 'staff' AND "
            "changed_by_user_id IS NULL)",
            name="actor_user_valid",
        ),
        Index(
            "ix_order_history_order_created",
            "order_id",
            "created_at",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    order_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    previous_status: Mapped[OrderStatus | None] = mapped_column(
        enum_type(
            OrderStatus,
            "history_previous_status",
        ),
        nullable=True,
    )

    new_status: Mapped[OrderStatus] = mapped_column(
        enum_type(
            OrderStatus,
            "history_new_status",
        ),
        nullable=False,
    )

    changed_by_user_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    actor_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    source: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
