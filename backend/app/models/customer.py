from uuid import UUID

from sqlalchemy import (
    Boolean,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import (
    ActiveMixin,
    TimestampMixin,
    UUIDMixin,
)


class Customer(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Cliente registrado en el restaurante."""

    __tablename__ = "customers"

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "phone",
            name="uq_customers_restaurant_phone",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_customers_restaurant_id",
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

    phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    full_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    email: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"Customer(id={self.id})"


class CustomerAddress(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Direcciones registradas por el cliente."""

    __tablename__ = "customer_addresses"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
        ),
        Index(
            "uq_customer_default_address",
            "restaurant_id",
            "customer_id",
            unique=True,
            postgresql_where=text("is_default = true AND active = true"),
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    customer_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    label: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    address: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    neighborhood: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    city: Mapped[str] = mapped_column(
        String(100),
        default="Bogotá",
        nullable=False,
    )

    instructions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    is_default: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
