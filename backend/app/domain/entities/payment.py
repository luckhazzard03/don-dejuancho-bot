from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.exceptions import (
    ConflictError,
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)
from app.domain.value_objects import Money


@dataclass(slots=True)
class PaymentMethod:
    """Metodo de pago configurado por el restaurante."""

    id: UUID
    restaurant_id: UUID
    code: str
    name: str
    description: str | None = None
    instructions: str | None = None
    requires_reference: bool = False
    requires_receipt: bool = False
    active: bool = True
    account_number: str | None = None
    payment_key: str | None = None
    qr_reference: str | None = None

    def __post_init__(self) -> None:
        self.code = self.code.strip().lower()
        self.name = self.name.strip()

        if not self.code or len(self.code) > 50:
            raise ValidationError(
                "Codigo de metodo de pago invalido.",
                field="code",
            )

        if not self.name or len(self.name) > 100:
            raise ValidationError(
                "Nombre de metodo de pago invalido.",
                field="name",
            )

    @property
    def is_cash(self) -> bool:
        return self.code == "cash"

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def ensure_active(self) -> None:
        if not self.active:
            raise ConflictError(
                "El metodo de pago no esta habilitado.",
                code="PAYMENT_METHOD_INACTIVE",
            )


@dataclass(frozen=True, slots=True)
class PaymentMethodSnapshot:
    """Condiciones originales del metodo de pago."""

    code: str
    name: str
    instructions: str | None
    requires_reference: bool
    requires_receipt: bool
    account_number: str | None = None
    payment_key: str | None = None
    qr_reference: str | None = None

    @classmethod
    def from_method(
        cls,
        method: PaymentMethod,
    ) -> "PaymentMethodSnapshot":
        return cls(
            code=method.code,
            name=method.name,
            instructions=method.instructions,
            requires_reference=method.requires_reference,
            requires_receipt=method.requires_receipt,
            account_number=method.account_number,
            payment_key=method.payment_key,
            qr_reference=method.qr_reference,
        )

    @property
    def is_cash(self) -> bool:
        return self.code == "cash"


@dataclass(slots=True)
class PaymentRefund:
    """Devolucion parcial o total de un pago."""

    id: UUID
    restaurant_id: UUID
    payment_id: UUID
    authorized_by_user_id: UUID
    amount: Money
    reason: str
    idempotency_key: str
    status: RefundStatus = RefundStatus.PENDING
    transaction_reference: str | None = None
    confirmed_at: datetime | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.amount, Money) or self.amount.is_zero():
            raise ValidationError(
                "El importe de devolucion debe ser positivo.",
                field="amount",
            )

        if not isinstance(self.authorized_by_user_id, UUID):
            raise ValidationError(
                "Debe identificarse al empleado autorizado.",
                field="authorized_by_user_id",
            )

        if not self.reason.strip():
            raise ValidationError(
                "Debe indicar el motivo de la devolucion.",
                field="reason",
            )

        if not self.idempotency_key.strip() or len(self.idempotency_key) > 150:
            raise ValidationError(
                "Clave de idempotencia invalida.",
                field="idempotency_key",
            )

        if self.status == RefundStatus.CONFIRMED and self.confirmed_at is None:
            raise ValidationError(
                "La devolucion requiere fecha de confirmacion.",
                field="confirmed_at",
            )

    @property
    def is_confirmed(self) -> bool:
        return self.status == RefundStatus.CONFIRMED

    @property
    def is_pending(self) -> bool:
        return self.status == RefundStatus.PENDING

    def _ensure_pending(self, target: RefundStatus) -> None:
        if not self.is_pending:
            raise InvalidStateTransitionError(
                self.status.value,
                target.value,
            )

    def _confirm(
        self,
        transaction_reference: str | None = None,
    ) -> None:
        self._ensure_pending(RefundStatus.CONFIRMED)

        if transaction_reference is not None:
            transaction_reference = transaction_reference.strip()

            if not transaction_reference or len(transaction_reference) > 150:
                raise ValidationError(
                    "Referencia de devolucion invalida.",
                    field="transaction_reference",
                )

        self.transaction_reference = transaction_reference
        self.confirmed_at = datetime.now(UTC)
        self.status = RefundStatus.CONFIRMED

    def _fail(self) -> None:
        self._ensure_pending(RefundStatus.FAILED)
        self.status = RefundStatus.FAILED

    def _cancel(self) -> None:
        self._ensure_pending(RefundStatus.CANCELLED)
        self.status = RefundStatus.CANCELLED


@dataclass(slots=True)
class Payment:
    """Entidad principal de pagos."""

    id: UUID
    restaurant_id: UUID
    order_id: UUID
    payment_method_id: UUID
    amount: Money
    idempotency_key: str

    status: PaymentStatus = PaymentStatus.PENDING
    received_amount: Money | None = None
    change_amount: Money = field(default_factory=Money.zero)

    transaction_reference: str | None = None
    receipt_reference: str | None = None

    confirmed_by_user_id: UUID | None = None
    confirmed_at: datetime | None = None

    failure_reason: str | None = None
    notes: str | None = None

    _refunds: list[PaymentRefund] = field(
        default_factory=list,
        repr=False,
    )

    payment_method_snapshot: PaymentMethodSnapshot | None = None

    def __post_init__(self) -> None:
        self._refunds = list(self._refunds)

        if not isinstance(self.amount, Money) or self.amount.is_zero():
            raise ValidationError(
                "El importe del pago debe ser positivo.",
                field="amount",
            )

        if not self.idempotency_key.strip() or len(self.idempotency_key) > 150:
            raise ValidationError(
                "Clave de idempotencia invalida.",
                field="idempotency_key",
            )

        if not isinstance(self.change_amount, Money):
            raise ValidationError(
                "Importe de cambio invalido.",
                field="change_amount",
            )

        expected_change = Money.zero()

        if self.received_amount is not None:
            if not isinstance(self.received_amount, Money):
                raise ValidationError(
                    "Importe recibido invalido.",
                    field="received_amount",
                )

            expected_change = self.received_amount - self.amount

        if self.change_amount != expected_change:
            raise ValidationError(
                "El cambio no corresponde al importe recibido.",
                field="change_amount",
            )

        if self.status in {
            PaymentStatus.CONFIRMED,
            PaymentStatus.PARTIALLY_REFUNDED,
            PaymentStatus.REFUNDED,
        } and (self.confirmed_at is None or self.confirmed_by_user_id is None):
            raise ValidationError(
                "El pago requiere datos de confirmacion.",
                field="confirmed_at",
            )

        refund_ids = set()
        refund_keys = set()

        for refund in self._refunds:
            if (
                refund.payment_id != self.id
                or refund.restaurant_id != self.restaurant_id
            ):
                raise ValidationError(
                    "La devolucion no pertenece al pago.",
                    field="refunds",
                )

            if refund.id in refund_ids or refund.idempotency_key in refund_keys:
                raise ValidationError(
                    "Existen devoluciones duplicadas.",
                    field="refunds",
                )

            refund_ids.add(refund.id)
            refund_keys.add(refund.idempotency_key)

        if (
            self.refunded_amount + self.pending_refund_amount
        ).amount > self.amount.amount:
            raise ValidationError(
                "Las devoluciones superan el pago original.",
                field="refunds",
            )

        self._validate_refund_status()

    @classmethod
    def create(
        cls,
        restaurant_id: UUID,
        order_id: UUID,
        method: PaymentMethod,
        amount: Money,
        idempotency_key: str,
    ) -> "Payment":
        method.ensure_active()

        if method.restaurant_id != restaurant_id:
            raise ValidationError(
                "El metodo no pertenece al restaurante.",
                field="payment_method_id",
            )

        return cls(
            id=uuid4(),
            restaurant_id=restaurant_id,
            order_id=order_id,
            payment_method_id=method.id,
            payment_method_snapshot=PaymentMethodSnapshot.from_method(method),
            amount=amount,
            idempotency_key=idempotency_key,
        )

    @property
    def refunds(self) -> tuple[PaymentRefund, ...]:
        return tuple(self._refunds)

    @property
    def is_confirmed(self) -> bool:
        return self.status == PaymentStatus.CONFIRMED

    @property
    def has_received_funds(self) -> bool:
        return self.status in {
            PaymentStatus.CONFIRMED,
            PaymentStatus.PARTIALLY_REFUNDED,
            PaymentStatus.REFUNDED,
        }

    @property
    def refunded_amount(self) -> Money:
        total = Money.zero()

        for refund in self._refunds:
            if refund.is_confirmed:
                total = total + refund.amount

        return total

    @property
    def pending_refund_amount(self) -> Money:
        total = Money.zero()

        for refund in self._refunds:
            if refund.is_pending:
                total = total + refund.amount

        return total

    @property
    def net_paid_amount(self) -> Money:
        if not self.has_received_funds:
            return Money.zero()

        return self.amount - self.refunded_amount

    @property
    def refundable_amount(self) -> Money:
        if not self.has_received_funds:
            return Money.zero()

        return self.net_paid_amount - self.pending_refund_amount

    @property
    def can_refund(self) -> bool:
        return (
            self.status
            in {
                PaymentStatus.CONFIRMED,
                PaymentStatus.PARTIALLY_REFUNDED,
            }
            and not self.refundable_amount.is_zero()
        )

    def _validate_refund_status(self) -> None:
        refunded = self.refunded_amount

        if not self.has_received_funds:
            if not refunded.is_zero() or not self.pending_refund_amount.is_zero():
                raise ValidationError(
                    "El pago no admite devoluciones.",
                    field="refunds",
                )

            return

        expected_status = PaymentStatus.CONFIRMED

        if refunded == self.amount:
            expected_status = PaymentStatus.REFUNDED
        elif not refunded.is_zero():
            expected_status = PaymentStatus.PARTIALLY_REFUNDED

        if self.status != expected_status:
            raise ValidationError(
                "Estado de pago inconsistente con sus devoluciones.",
                field="status",
            )

    def _ensure_pending(self, target: PaymentStatus) -> None:
        if self.status != PaymentStatus.PENDING:
            raise InvalidStateTransitionError(
                self.status.value,
                target.value,
            )

    def confirm(
        self,
        method: PaymentMethod,
        confirmed_by_user_id: UUID,
        received_amount: Money | None = None,
        transaction_reference: str | None = None,
        receipt_reference: str | None = None,
    ) -> None:
        self._ensure_pending(PaymentStatus.CONFIRMED)

        if (
            method.id != self.payment_method_id
            or method.restaurant_id != self.restaurant_id
        ):
            raise ValidationError(
                "El metodo no corresponde al pago.",
                field="payment_method_id",
            )

        if not isinstance(confirmed_by_user_id, UUID):
            raise ValidationError(
                "Debe identificarse al empleado.",
                field="confirmed_by_user_id",
            )

        if transaction_reference is not None:
            transaction_reference = transaction_reference.strip()

            if len(transaction_reference) > 150:
                raise ValidationError(
                    "Referencia demasiado extensa.",
                    field="transaction_reference",
                )

        if receipt_reference is not None:
            receipt_reference = receipt_reference.strip()

        conditions = self.payment_method_snapshot or method

        if conditions.requires_reference and not transaction_reference:
            raise ValidationError(
                "Se requiere referencia de transaccion.",
                field="transaction_reference",
            )

        if conditions.requires_receipt and not receipt_reference:
            raise ValidationError(
                "Se requiere comprobante de pago.",
                field="receipt_reference",
            )

        change = Money.zero()

        if conditions.is_cash:
            if not isinstance(received_amount, Money):
                raise ValidationError(
                    "Debe indicar el efectivo recibido.",
                    field="received_amount",
                )

            if received_amount.amount < self.amount.amount:
                raise ValidationError(
                    "El efectivo recibido es insuficiente.",
                    field="received_amount",
                )

            change = received_amount - self.amount

        elif received_amount is not None:
            raise ValidationError(
                "El efectivo recibido solo aplica a pagos en efectivo.",
                field="received_amount",
            )

        self.received_amount = received_amount
        self.change_amount = change
        self.transaction_reference = transaction_reference
        self.receipt_reference = receipt_reference
        self.confirmed_by_user_id = confirmed_by_user_id
        self.confirmed_at = datetime.now(UTC)
        self.status = PaymentStatus.CONFIRMED

    def fail(self, reason: str) -> None:
        self._ensure_pending(PaymentStatus.FAILED)

        if not reason.strip():
            raise ValidationError(
                "Debe indicar el motivo del fallo.",
                field="reason",
            )

        self.failure_reason = reason.strip()
        self.status = PaymentStatus.FAILED

    def request_refund(
        self,
        amount: Money,
        reason: str,
        authorized_by_user_id: UUID,
        idempotency_key: str,
    ) -> PaymentRefund:
        if not isinstance(amount, Money) or amount.is_zero():
            raise ValidationError(
                "Importe de devolucion invalido.",
                field="amount",
            )

        for refund in self._refunds:
            if refund.idempotency_key == idempotency_key:
                if (
                    refund.amount != amount
                    or refund.reason != reason
                    or refund.authorized_by_user_id != authorized_by_user_id
                ):
                    raise ConflictError(
                        "La clave ya corresponde a otra devolucion.",
                        code="IDEMPOTENCY_CONFLICT",
                    )

                return refund

        if not self.can_refund:
            raise ConflictError(
                "El pago no admite devoluciones.",
                code="PAYMENT_NOT_REFUNDABLE",
            )

        if amount.amount > self.refundable_amount.amount:
            raise ValidationError(
                "La devolucion supera el saldo disponible.",
                field="amount",
            )

        refund = PaymentRefund(
            id=uuid4(),
            restaurant_id=self.restaurant_id,
            payment_id=self.id,
            authorized_by_user_id=authorized_by_user_id,
            amount=amount,
            reason=reason,
            idempotency_key=idempotency_key,
        )

        self._refunds.append(refund)

        return refund

    def get_refund(self, refund_id: UUID) -> PaymentRefund:
        for refund in self._refunds:
            if refund.id == refund_id:
                return refund

        raise NotFoundError(
            "Devolucion",
            str(refund_id),
        )

    def confirm_refund(
        self,
        refund_id: UUID,
        transaction_reference: str | None = None,
    ) -> PaymentRefund:
        refund = self.get_refund(refund_id)

        if refund.is_confirmed:
            if refund.transaction_reference != transaction_reference:
                raise ConflictError(
                    "La devolucion ya fue confirmada.",
                    code="REFUND_ALREADY_CONFIRMED",
                )

            return refund

        refund._ensure_pending(RefundStatus.CONFIRMED)

        if not self.has_received_funds:
            raise ConflictError(
                "El pago no ha sido confirmado.",
                code="PAYMENT_NOT_CONFIRMED",
            )

        if refund.amount.amount > self.net_paid_amount.amount:
            raise ValidationError(
                "La devolucion supera el saldo pagado.",
                field="amount",
            )

        refund._confirm(transaction_reference)

        if self.refunded_amount == self.amount:
            self.status = PaymentStatus.REFUNDED
        else:
            self.status = PaymentStatus.PARTIALLY_REFUNDED

        return refund

    def fail_refund(self, refund_id: UUID) -> None:
        self.get_refund(refund_id)._fail()

    def cancel_refund(self, refund_id: UUID) -> None:
        self.get_refund(refund_id)._cancel()
