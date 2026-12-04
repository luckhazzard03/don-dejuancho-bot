from uuid import UUID, uuid4

from app.core.permissions import PermissionPolicy
from app.domain.entities.event import AutomationEvent
from app.domain.entities.payment import (
    Payment,
    PaymentMethod,
    PaymentRefund,
)
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.permission import Permission
from app.domain.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Money


class PaymentService:
    """Administracion transaccional de pagos."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._permissions = PermissionPolicy()

    def _authorize(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        permission: Permission,
    ) -> None:
        user = self._uow.users.get_by_id(restaurant_id, user_id)

        if user is None:
            raise AuthorizationError("Empleado no autorizado.")

        user.ensure_active()

        self._permissions.require_permission(user.role, permission)

    def _get_method(
        self,
        restaurant_id: UUID,
        method_id: UUID,
    ) -> PaymentMethod:
        method = self._uow.payments.get_payment_method(restaurant_id, method_id)

        if method is None:
            raise NotFoundError("Metodo de pago", method_id)

        return method

    def _lock_payment(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
    ) -> Payment:
        payment = self._uow.payments.get_by_id(restaurant_id, payment_id)

        if payment is None:
            raise NotFoundError("Pago", payment_id)

        self._uow.payments.lock_order(restaurant_id, payment.order_id)

        payment = self._uow.payments.get_for_update(restaurant_id, payment_id)

        if payment is None:
            raise NotFoundError("Pago", payment_id)

        return payment

    def _publish_event(
        self,
        payment: Payment,
        event_type: str,
        refund_id: UUID | None = None,
    ) -> None:
        suffix = str(refund_id) if refund_id else "payment"

        event = AutomationEvent(
            id=uuid4(),
            restaurant_id=payment.restaurant_id,
            event_type=event_type,
            aggregate_type="payment",
            aggregate_id=payment.id,
            idempotency_key=(f"payment:{payment.id}:{event_type}:{suffix}"),
            payload={
                "payment_id": str(payment.id),
                "order_id": str(payment.order_id),
                "amount": str(payment.amount.amount),
                "status": payment.status.value,
                "refund_id": str(refund_id) if refund_id else None,
            },
        )

        self._uow.events.add_automation(event)

    def list_methods(
        self,
        restaurant_id: UUID,
    ) -> list[PaymentMethod]:
        with self._uow:
            result = self.list_methods_in_transaction(restaurant_id)
            return result

    def list_methods_in_transaction(
        self,
        restaurant_id: UUID,
    ) -> list[PaymentMethod]:
        return self._uow.payments.list_payment_methods(
            restaurant_id,
            active_only=True,
        )

    def register_payment(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        method_id: UUID,
        amount: Money,
        idempotency_key: str,
        user_id: UUID,
    ) -> Payment:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_CREATE,
            )

            order = self._uow.orders.get_for_update(restaurant_id, order_id)

            if order is None:
                raise NotFoundError("Pedido", order_id)

            existing = self._uow.payments.get_by_idempotency_key(
                restaurant_id, idempotency_key
            )

            if existing is not None:
                if (
                    existing.order_id != order_id
                    or existing.payment_method_id != method_id
                    or existing.amount != amount
                ):
                    raise ConflictError(
                        "La clave corresponde a otro pago.",
                        code="IDEMPOTENCY_CONFLICT",
                    )

                return existing

            if order.status in {
                OrderStatus.CANCELLED,
                OrderStatus.REJECTED,
            }:
                raise ConflictError(
                    "El pedido no admite pagos.",
                    code="ORDER_NOT_PAYABLE",
                )

            payments = self._uow.payments.list_by_order(
                restaurant_id,
                order_id,
                for_update=True,
            )

            reserved = Money.zero()

            for payment in payments:
                if payment.status == PaymentStatus.PENDING:
                    reserved = reserved + payment.amount
                else:
                    reserved = reserved + payment.net_paid_amount

            if (reserved + amount).amount > order.total.amount:
                raise ConflictError(
                    "El pago supera el saldo disponible.",
                    code="PAYMENT_EXCEEDS_BALANCE",
                )

            method = self._get_method(restaurant_id, method_id)

            payment = Payment.create(
                restaurant_id=restaurant_id,
                order_id=order_id,
                method=method,
                amount=amount,
                idempotency_key=idempotency_key,
            )

            self._uow.payments.add(payment)
            self._uow.commit()

            return payment

    def confirm_payment(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
        user_id: UUID,
        *,
        received_amount: Money | None = None,
        transaction_reference: str | None = None,
        receipt_reference: str | None = None,
    ) -> Payment:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_CONFIRM,
            )

            payment = self._lock_payment(restaurant_id, payment_id)

            if payment.has_received_funds:
                if (
                    payment.received_amount != received_amount
                    or payment.transaction_reference != transaction_reference
                    or payment.receipt_reference != receipt_reference
                ):
                    raise ConflictError(
                        "El pago ya fue confirmado.",
                        code="PAYMENT_ALREADY_CONFIRMED",
                    )

                return payment

            order = self._uow.orders.get_by_id(restaurant_id, payment.order_id)

            if order is None:
                raise NotFoundError("Pedido", payment.order_id)

            if order.status in {
                OrderStatus.CANCELLED,
                OrderStatus.REJECTED,
            }:
                raise ConflictError(
                    "El pedido no admite confirmaciones.",
                    code="ORDER_NOT_PAYABLE",
                )

            payments = self._uow.payments.list_by_order(
                restaurant_id,
                payment.order_id,
                for_update=True,
            )

            paid = Money.zero()

            for existing in payments:
                if existing.id != payment.id:
                    paid = paid + existing.net_paid_amount

            if (paid + payment.amount).amount > order.total.amount:
                raise ConflictError(
                    "El pago supera el saldo.",
                    code="PAYMENT_EXCEEDS_BALANCE",
                )

            method = self._get_method(
                restaurant_id,
                payment.payment_method_id,
            )

            payment.confirm(
                method=method,
                confirmed_by_user_id=user_id,
                received_amount=received_amount,
                transaction_reference=transaction_reference,
                receipt_reference=receipt_reference,
            )

            self._uow.payments.update(payment)

            self._publish_event(payment, "payment.confirmed")

            self._uow.commit()

            return payment

    def fail_payment(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
        user_id: UUID,
        reason: str,
    ) -> Payment:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_FAIL,
            )

            payment = self._lock_payment(restaurant_id, payment_id)

            if payment.status == PaymentStatus.FAILED:
                return payment

            payment.fail(reason)

            self._uow.payments.update(payment)

            self._publish_event(payment, "payment.failed")

            self._uow.commit()

            return payment

    def request_refund(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
        user_id: UUID,
        amount: Money,
        reason: str,
        idempotency_key: str,
    ) -> PaymentRefund:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.REFUND_CREATE,
            )

            payment = self._lock_payment(restaurant_id, payment_id)

            existing = self._uow.payments.get_by_refund_key(
                restaurant_id, idempotency_key
            )

            if existing is not None:
                if (
                    existing.payment_id != payment_id
                    or existing.amount != amount
                    or existing.reason != reason
                    or existing.authorized_by_user_id != user_id
                ):
                    raise ConflictError(
                        "La clave corresponde a otra devolucion.",
                        code="IDEMPOTENCY_CONFLICT",
                    )

                return existing

            refund = payment.request_refund(
                amount=amount,
                reason=reason,
                authorized_by_user_id=user_id,
                idempotency_key=idempotency_key,
            )

            self._uow.payments.update(payment)

            self._publish_event(payment, "refund.requested", refund.id)

            self._uow.commit()

            return refund

    def confirm_refund(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
        refund_id: UUID,
        user_id: UUID,
        transaction_reference: str | None = None,
    ) -> PaymentRefund:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.REFUND_CONFIRM,
            )

            payment = self._lock_payment(restaurant_id, payment_id)

            existing = payment.get_refund(refund_id)
            already_confirmed = existing.is_confirmed

            refund = payment.confirm_refund(
                refund_id,
                transaction_reference,
            )

            if already_confirmed:
                return refund

            self._uow.payments.update(payment)

            self._publish_event(payment, "refund.confirmed", refund.id)

            self._uow.commit()

            return refund

    def cancel_refund(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
        refund_id: UUID,
        user_id: UUID,
    ) -> PaymentRefund:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.REFUND_CANCEL,
            )

            payment = self._lock_payment(restaurant_id, payment_id)

            payment.cancel_refund(refund_id)

            self._uow.payments.update(payment)
            self._uow.commit()

            return payment.get_refund(refund_id)

    def get_payment(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
    ) -> Payment:
        with self._uow:
            payment = self._uow.payments.get_by_id(restaurant_id, payment_id)
            if payment is None:
                raise NotFoundError("Pago", payment_id)
            return payment

    def list_order_payments(
        self,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> list[Payment]:
        with self._uow:
            order = self._uow.orders.get_by_id(restaurant_id, order_id)
            if order is None:
                raise NotFoundError("Pedido", order_id)

            return self._uow.payments.list_by_order(restaurant_id, order_id)

    def list_refunds(
        self,
        restaurant_id: UUID,
        payment_id: UUID,
    ) -> list[PaymentRefund]:
        payment = self.get_payment(restaurant_id, payment_id)
        return list(payment.refunds)

    def list_admin_methods(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        *,
        active_only: bool = False,
    ) -> list[PaymentMethod]:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_METHOD_MANAGE,
            )

            return self._uow.payments.list_payment_methods(
                restaurant_id,
                active_only=active_only,
            )

    def get_method(
        self,
        restaurant_id: UUID,
        method_id: UUID,
        user_id: UUID,
    ) -> PaymentMethod:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_METHOD_MANAGE,
            )

            return self._get_method(
                restaurant_id,
                method_id,
            )

    def create_method(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        *,
        code: str,
        name: str,
        description: str | None = None,
        instructions: str | None = None,
        requires_reference: bool = False,
        requires_receipt: bool = False,
        account_number: str | None = None,
        payment_key: str | None = None,
        qr_reference: str | None = None,
    ) -> PaymentMethod:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_METHOD_MANAGE,
            )

            method = PaymentMethod(
                id=uuid4(),
                restaurant_id=restaurant_id,
                code=code,
                name=name,
                description=description,
                instructions=instructions,
                requires_reference=requires_reference,
                requires_receipt=requires_receipt,
                account_number=account_number,
                payment_key=payment_key,
                qr_reference=qr_reference,
                active=True,
            )

            existing = self._uow.payments.get_method_by_code(
                restaurant_id,
                method.code,
            )

            if existing is not None:
                raise ConflictError(
                    "El codigo del metodo de pago ya existe.",
                    code="PAYMENT_METHOD_CODE_CONFLICT",
                )

            self._uow.payments.add_payment_method(method)
            self._uow.commit()

            return method

    def update_method(
        self,
        restaurant_id: UUID,
        method_id: UUID,
        user_id: UUID,
        *,
        name: str,
        description: str | None = None,
        instructions: str | None = None,
        requires_reference: bool = False,
        requires_receipt: bool = False,
        account_number: str | None = None,
        payment_key: str | None = None,
        qr_reference: str | None = None,
    ) -> PaymentMethod:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_METHOD_MANAGE,
            )

            current = self._get_method(
                restaurant_id,
                method_id,
            )

            method = PaymentMethod(
                id=current.id,
                restaurant_id=current.restaurant_id,
                code=current.code,
                name=name,
                description=description,
                instructions=instructions,
                requires_reference=requires_reference,
                requires_receipt=requires_receipt,
                account_number=account_number,
                payment_key=payment_key,
                qr_reference=qr_reference,
                active=current.active,
            )

            self._uow.payments.update_payment_method(method)
            self._uow.commit()

            return method

    def set_method_active(
        self,
        restaurant_id: UUID,
        method_id: UUID,
        user_id: UUID,
        *,
        active: bool,
    ) -> PaymentMethod:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.PAYMENT_METHOD_MANAGE,
            )

            method = self._get_method(
                restaurant_id,
                method_id,
            )

            if method.active == active:
                return method

            if active:
                method.activate()
            else:
                method.deactivate()

            self._uow.payments.update_payment_method(method)
            self._uow.commit()

            return method
