from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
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
from app.db.types import enum_type
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus


class PaymentMethod(
    UUIDMixin,
    TimestampMixin,
    ActiveMixin,
    Base,
):
    """Métodos de pago habilitados por el restaurante."""

    __tablename__ = "payment_methods"

    __table_args__ = (
        UniqueConstraint(
            "restaurant_id",
            "code",
            name="uq_payment_methods_restaurant_code",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_payment_methods_restaurant_id",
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

    code: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    instructions: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    requires_reference: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    requires_receipt: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )

    account_number: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    payment_key: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    qr_reference: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    def __repr__(self) -> str:
        return f"PaymentMethod(code={self.code})"


class Payment(UUIDMixin, TimestampMixin, Base):
    """Registro financiero asociado a un pedido."""

    __tablename__ = "payments"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "order_id"],
            ["orders.restaurant_id", "orders.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "payment_method_id"],
            [
                "payment_methods.restaurant_id",
                "payment_methods.id",
            ],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "confirmed_by_user_id"],
            ["users.restaurant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_payments_restaurant_id",
        ),
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_payments_idempotency_key",
        ),
        CheckConstraint(
            "amount > 0",
            name="amount_positive",
        ),
        CheckConstraint(
            "received_amount IS NULL OR received_amount >= amount",
            name="received_amount_valid",
        ),
        CheckConstraint(
            "change_amount >= 0",
            name="change_amount_non_negative",
        ),
        CheckConstraint(
            "(received_amount IS NULL AND change_amount = 0) "
            "OR (received_amount IS NOT NULL AND "
            "change_amount = received_amount - amount)",
            name="change_amount_valid",
        ),
        CheckConstraint(
            "status NOT IN "
            "('confirmed', 'refunded', 'partially_refunded') "
            "OR (confirmed_at IS NOT NULL AND "
            "confirmed_by_user_id IS NOT NULL)",
            name="confirmation_required",
        ),
        Index(
            "ix_payments_restaurant_status",
            "restaurant_id",
            "status",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    order_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    payment_method_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    received_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2),
        nullable=True,
    )

    change_amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        default=Decimal("0.00"),
        server_default="0",
        nullable=False,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="COP",
        server_default="COP",
        nullable=False,
    )

    status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus, "payment_status"),
        default=PaymentStatus.PENDING,
        server_default=PaymentStatus.PENDING.value,
        nullable=False,
    )

    transaction_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    receipt_reference: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    confirmed_by_user_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    failure_reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    payment_method_snapshot: Mapped[dict | None] = mapped_column(
        JSON(none_as_null=True),
        nullable=True,
    )

    def calculate_change(self) -> Decimal:
        """Calcula el cambio que debe recibir el cliente."""

        if self.received_amount is None:
            return Decimal("0.00")

        if self.received_amount < self.amount:
            raise ValueError("El dinero recibido es insuficiente.")

        return self.received_amount - self.amount

    def is_confirmed(self) -> bool:
        return self.status == PaymentStatus.CONFIRMED

    def can_refund(self) -> bool:
        return self.status in {
            PaymentStatus.CONFIRMED,
            PaymentStatus.PARTIALLY_REFUNDED,
        }

    def __repr__(self) -> str:
        return f"Payment(id={self.id}, amount={self.amount}, status={self.status})"


class PaymentRefund(UUIDMixin, TimestampMixin, Base):
    """Registro de devolución total o parcial."""

    __tablename__ = "payment_refunds"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "payment_id"],
            ["payments.restaurant_id", "payments.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "authorized_by_user_id"],
            ["users.restaurant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "idempotency_key",
            name="uq_payment_refunds_idempotency_key",
        ),
        CheckConstraint(
            "amount > 0",
            name="amount_positive",
        ),
        CheckConstraint(
            "status != 'confirmed' OR confirmed_at IS NOT NULL",
            name="confirmation_required",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    payment_id: Mapped[UUID] = mapped_column(
        nullable=False,
        index=True,
    )

    authorized_by_user_id: Mapped[UUID] = mapped_column(
        nullable=False,
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(14, 2),
        nullable=False,
    )

    status: Mapped[RefundStatus] = mapped_column(
        enum_type(RefundStatus, "refund_status"),
        default=RefundStatus.PENDING,
        server_default=RefundStatus.PENDING.value,
        nullable=False,
    )

    reason: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    transaction_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def is_confirmed(self) -> bool:
        return self.status == RefundStatus.CONFIRMED
