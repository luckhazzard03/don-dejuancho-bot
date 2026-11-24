from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin
from app.domain.enums.cart_status import CartStatus


class Cart(
    UUIDMixin,
    TimestampMixin,
    Base,
):
    """Carrito de compra asociado a un cliente."""

    __tablename__ = "carts"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_carts_restaurant_id",
        ),
        Index(
            "uq_active_cart_per_customer",
            "restaurant_id",
            "customer_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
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

    status: Mapped[CartStatus] = mapped_column(
        Enum(
            CartStatus,
            name="cart_status",
            native_enum=False,
            create_constraint=True,
            values_callable=lambda enum: [item.value for item in enum],
        ),
        default=CartStatus.ACTIVE,
        server_default=CartStatus.ACTIVE.value,
        nullable=False,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def is_active(self) -> bool:
        return self.status == CartStatus.ACTIVE


class CartItem(
    UUIDMixin,
    TimestampMixin,
    Base,
):
    """Producto seleccionado dentro del carrito."""

    __tablename__ = "cart_items"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "cart_id"],
            ["carts.restaurant_id", "carts.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "product_id"],
            ["products.restaurant_id", "products.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_cart_items_restaurant_id",
        ),
        CheckConstraint(
            "quantity > 0",
            name="quantity_positive",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    cart_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    product_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )


class CartItemModifier(
    UUIDMixin,
    TimestampMixin,
    Base,
):
    """Adicional seleccionado para un producto."""

    __tablename__ = "cart_item_modifiers"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "cart_item_id"],
            ["cart_items.restaurant_id", "cart_items.id"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "modifier_id"],
            ["modifiers.restaurant_id", "modifiers.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "cart_item_id",
            "modifier_id",
            name="uq_cart_item_modifier",
        ),
        CheckConstraint(
            "quantity > 0",
            name="quantity_positive",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    cart_item_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    modifier_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
    )
