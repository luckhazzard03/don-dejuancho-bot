from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import (
    ActiveMixin,
    TimestampMixin,
    UUIDMixin,
)


class Product(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Productos disponibles en el restaurante."""

    __tablename__ = "products"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "category_id"],
            ["categories.restaurant_id", "categories.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_products_restaurant_id",
        ),
        CheckConstraint(
            "price >= 0",
            name="price_non_negative",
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

    category_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    image_url: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )

    price_verified: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    def is_sellable(self) -> bool:
        """Determina si el producto puede venderse."""

        return self.active and self.available and self.price_verified

    def __repr__(self) -> str:
        return f"Product(id={self.id}, name={self.name})"
