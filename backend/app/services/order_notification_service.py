from typing import ClassVar
from uuid import uuid4

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.kitchen_ticket_builder import (
    KitchenTicketBuilder,
)
from app.chatbot.builders.text_builder import TextBuilder
from app.domain.entities.event import (
    AutomationEvent,
    NotificationDelivery,
)
from app.domain.entities.order import Order
from app.domain.entities.user import User
from app.domain.enums.notification_type import NotificationType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import PhoneNumber
from app.services.notification_service import NotificationService


class OrderNotificationService:
    """Genera notificaciones comerciales persistentes."""

    STATUS_MESSAGES: ClassVar[dict[OrderStatus, str]] = {
        OrderStatus.ACCEPTED: "Tu pedido fue aceptado.",
        OrderStatus.PREPARING: "Estamos preparando tu pedido.",
        OrderStatus.READY: "Tu pedido esta listo.",
        OrderStatus.DISPATCHED: "Tu pedido va en camino.",
        OrderStatus.DELIVERED: "Tu pedido fue entregado.",
        OrderStatus.CANCELLED: "Tu pedido fue cancelado.",
        OrderStatus.REJECTED: "Tu pedido fue rechazado.",
    }

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._notifications = NotificationService(uow)

    def _staff(
        self,
        order: Order,
        roles: tuple[UserRole, ...],
    ) -> list[User]:
        result = []

        for role in roles:
            offset = 0

            while True:
                users = self._uow.users.list_by_restaurant(
                    order.restaurant_id,
                    role=role,
                    active_only=True,
                    limit=50,
                    offset=offset,
                )

                result.extend(
                    user
                    for user in users
                    if user.can_use_whatsapp()
                    and user.restaurant_id == order.restaurant_id
                )

                if len(users) < 50:
                    break

                offset += 50

        return result

    def _enqueue(
        self,
        event: AutomationEvent,
        order: Order,
        recipient: PhoneNumber,
        notification_type: NotificationType,
        payload: dict,
        suffix: str,
    ) -> None:
        notification = NotificationDelivery(
            id=uuid4(),
            restaurant_id=order.restaurant_id,
            notification_type=notification_type,
            recipient_phone=recipient,
            idempotency_key=(f"order-notify:{event.id}:{suffix}"),
            automation_event_id=event.id,
            order_id=order.id,
            payload=payload,
        )

        self._notifications.enqueue_in_transaction(notification)

    def _new_order(
        self,
        event: AutomationEvent,
        order: Order,
    ) -> None:
        staff = self._staff(
            order,
            (
                UserRole.OWNER,
                UserRole.ADMIN,
                UserRole.CASHIER,
            ),
        )

        payload = ButtonBuilder.build(
            body=(
                "*NUEVO PEDIDO*\n"
                f"Pedido: {order.order_number}\n"
                f"Unidades: {order.total_quantity}\n"
                f"Total: ${order.total.amount:,.0f} COP"
            ),
            buttons=[
                (
                    f"staff:accepted:{order.id}",
                    "Aceptar pedido",
                ),
                (
                    f"staff:view:{order.id}",
                    "Ver pedido",
                ),
            ],
        )

        for user in staff:
            if user.phone is not None:
                self._enqueue(
                    event,
                    order,
                    user.phone,
                    NotificationType.ORDER_CREATED,
                    payload,
                    f"staff:{user.id}",
                )

    def _kitchen_ticket(
        self,
        event: AutomationEvent,
        order: Order,
    ) -> None:
        staff = self._staff(
            order,
            (UserRole.KITCHEN,),
        )

        tickets = KitchenTicketBuilder.build(order)

        actions = ButtonBuilder.build(
            body=f"Gestionar pedido {order.order_number}",
            buttons=[
                (
                    f"staff:preparing:{order.id}",
                    "Preparar pedido",
                ),
                (
                    f"staff:ready:{order.id}",
                    "Pedido listo",
                ),
            ],
        )

        for user in staff:
            if user.phone is None:
                continue

            for index, payload in enumerate((*tickets, actions)):
                self._enqueue(
                    event,
                    order,
                    user.phone,
                    NotificationType.KITCHEN_TICKET,
                    payload,
                    f"kitchen:{user.id}:{index}",
                )

    def _dispatch_notification(
        self,
        event: AutomationEvent,
        order: Order,
        target: OrderStatus,
    ) -> None:
        staff = self._staff(
            order,
            (
                UserRole.OWNER,
                UserRole.ADMIN,
                UserRole.DISPATCHER,
            ),
        )

        title = (
            "Despachar pedido"
            if target == OrderStatus.DISPATCHED
            else "Confirmar entrega"
        )

        payload = ButtonBuilder.build(
            body=(
                "*GESTION DE ENTREGA*\\n"
                f"Pedido: {order.order_number}\\n"
                f"Modalidad: {order.fulfillment_type.value}"
            ),
            buttons=[
                (
                    f"staff:{target.value}:{order.id}",
                    title,
                ),
                (
                    f"staff:view:{order.id}",
                    "Ver pedido",
                ),
            ],
        )

        for user in staff:
            if user.phone is not None:
                self._enqueue(
                    event,
                    order,
                    user.phone,
                    NotificationType(f"order_{order.status.value}"),
                    payload,
                    f"dispatch:{user.id}:{target.value}",
                )

    def _status_changed(
        self,
        event: AutomationEvent,
        order: Order,
        status: OrderStatus,
    ) -> None:
        message = self.STATUS_MESSAGES.get(status)

        if message is None:
            return

        payload = TextBuilder.build(
            f"*ACTUALIZACION DE PEDIDO*\nPedido: {order.order_number}\n\n{message}"
        )

        self._enqueue(
            event,
            order,
            order.customer_phone,
            NotificationType(f"order_{status.value}"),
            payload,
            "customer",
        )

        if status == OrderStatus.ACCEPTED:
            self._kitchen_ticket(event, order)

        elif status == OrderStatus.READY:
            target = (
                OrderStatus.DISPATCHED
                if order.requires_delivery
                else OrderStatus.DELIVERED
            )
            self._dispatch_notification(event, order, target)

        elif status == OrderStatus.DISPATCHED:
            self._dispatch_notification(
                event,
                order,
                OrderStatus.DELIVERED,
            )

    def __call__(
        self,
        event: AutomationEvent,
    ) -> None:
        if event.event_type not in {
            "order.created",
            "order.status_changed",
        }:
            raise ConflictError(
                "Evento comercial invalido.",
                code="INVALID_ORDER_EVENT",
            )

        if (
            event.aggregate_type != "order"
            or event.aggregate_id is None
            or event.payload.get("order_id") != str(event.aggregate_id)
        ):
            raise ConflictError(
                "Referencia de pedido invalida.",
                code="ORDER_EVENT_MISMATCH",
            )

        with self._uow:
            order = self._uow.orders.get_for_update(
                event.restaurant_id,
                event.aggregate_id,
            )

            if order is None:
                raise NotFoundError(
                    "Pedido",
                    event.aggregate_id,
                )

            status = OrderStatus(event.payload["status"])

            # Evita generar instrucciones operativas obsoletas.
            if order.status != status:
                return

            if event.event_type == "order.created":
                if status == OrderStatus.PENDING:
                    self._new_order(event, order)

            else:
                self._status_changed(
                    event,
                    order,
                    status,
                )

            self._uow.commit()
