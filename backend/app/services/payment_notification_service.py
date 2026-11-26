from uuid import UUID, uuid4

from app.chatbot.builders.text_builder import TextBuilder
from app.domain.entities.event import (
    AutomationEvent,
    NotificationDelivery,
)
from app.domain.enums.notification_type import NotificationType
from app.domain.enums.payment_status import PaymentStatus
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.notification_service import NotificationService


class PaymentNotificationService:
    """Notificaciones persistentes de pagos y devoluciones."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._notifications = NotificationService(uow)

    def __call__(self, event: AutomationEvent) -> None:
        if event.event_type not in {
            "payment.confirmed",
            "payment.failed",
            "refund.requested",
            "refund.confirmed",
        }:
            raise ConflictError(
                "Evento financiero invalido.",
                code="INVALID_PAYMENT_EVENT",
            )

        if (
            event.aggregate_type != "payment"
            or event.aggregate_id is None
            or event.payload.get("payment_id") != str(event.aggregate_id)
        ):
            raise ConflictError(
                "Referencia de pago invalida.",
                code="PAYMENT_EVENT_MISMATCH",
            )

        with self._uow:
            payment = self._uow.payments.get_by_id(
                event.restaurant_id,
                event.aggregate_id,
            )

            if payment is None:
                raise NotFoundError(
                    "Pago",
                    event.aggregate_id,
                )

            if payment.restaurant_id != event.restaurant_id or event.payload.get(
                "order_id"
            ) != str(payment.order_id):
                raise ConflictError(
                    "Referencia de pedido inconsistente.",
                    code="PAYMENT_ORDER_MISMATCH",
                )

            order = self._uow.orders.get_by_id(
                event.restaurant_id,
                payment.order_id,
            )

            if order is None:
                raise NotFoundError(
                    "Pedido",
                    payment.order_id,
                )

            amount = payment.amount.amount

            if event.event_type == "payment.confirmed":
                if payment.status != PaymentStatus.CONFIRMED:
                    return

                kind = NotificationType.PAYMENT_CONFIRMED
                message = "Tu pago fue confirmado."

            elif event.event_type == "payment.failed":
                if payment.status != PaymentStatus.FAILED:
                    return

                kind = NotificationType.PAYMENT_REJECTED
                message = (
                    "No fue posible confirmar tu pago. Comunicate con nuestro personal."
                )

            else:
                refund_id = UUID(event.payload["refund_id"])
                refund = payment.get_refund(refund_id)
                amount = refund.amount.amount

                if event.event_type == "refund.requested":
                    if not refund.is_pending:
                        return

                    kind = NotificationType.REFUND_REQUESTED
                    message = "Tu solicitud de devolucion fue registrada."

                else:
                    if not refund.is_confirmed:
                        return

                    kind = NotificationType.REFUND_CONFIRMED
                    message = "Tu devolucion fue confirmada."

            payload = TextBuilder.build(
                "*ACTUALIZACION DE PAGO*\n"
                f"Pedido: {order.order_number}\n"
                f"Importe: ${amount:,.2f} COP\n\n"
                f"{message}"
            )

            notification = NotificationDelivery(
                id=uuid4(),
                restaurant_id=event.restaurant_id,
                notification_type=kind,
                recipient_phone=order.customer_phone,
                idempotency_key=f"payment-notify:{event.id}",
                automation_event_id=event.id,
                order_id=order.id,
                payload=payload,
            )

            self._notifications.enqueue_in_transaction(notification)

            self._uow.commit()
