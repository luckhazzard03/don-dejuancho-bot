from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import (
    ActiveMixin,
    TimestampMixin,
    UUIDMixin,
)


class ModifierGroup(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Grupo de opciones adicionales."""

    __tablename__ = "modifier_groups"

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_modifier_groups_restaurant_id",
        ),
        CheckConstraint(
            "min_select >= 0",
            name="min_select_valid",
        ),
        CheckConstraint(
            "max_select >= min_select",
            name="max_select_valid",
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

    min_select: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )

    max_select: Mapped[int] = mapped_column(
        Integer,
        default=1,
        nullable=False,
    )


class Modifier(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Adicional individual de un producto."""

    __tablename__ = "modifiers"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "group_id"],
            [
                "modifier_groups.restaurant_id",
                "modifier_groups.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_modifiers_restaurant_id",
        ),
        CheckConstraint(
            "extra_price >= 0",
            name="extra_price_non_negative",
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

    group_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    extra_price: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        nullable=False,
    )

    available: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )


class ProductModifierGroup(
    UUIDMixin,
    Base,
):
    """Relaciona productos con grupos de adicionales."""

    __tablename__ = "product_modifier_groups"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "product_id"],
            ["products.restaurant_id", "products.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "group_id"],
            [
                "modifier_groups.restaurant_id",
                "modifier_groups.id",
            ],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "product_id",
            "group_id",
            name="uq_product_modifier_group",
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

    product_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    group_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )
