from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    Integer,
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


class Category(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Categorías del catálogo de productos."""

    __tablename__ = "categories"

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "name",
            name="uq_categories_restaurant_name",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_categories_restaurant_id",
        ),
        CheckConstraint(
            "sort_order >= 0",
            name="sort_order_non_negative",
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

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    sort_order: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )

    def __repr__(self) -> str:
        return f"Category(id={self.id}, name={self.name})"
