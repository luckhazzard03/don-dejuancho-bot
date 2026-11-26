from uuid import UUID

from app.chatbot.builders.order_builder import OrderBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse
from app.chatbot.strategies.order_strategy import OrderStrategy
from app.core.permissions import PermissionPolicy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.permission import Permission
from app.domain.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.order_service import OrderService


class StaffStrategy(OrderStrategy):
    """Gestion de pedidos por empleados autorizados."""

    def __init__(self, uow: UnitOfWork) -> None:
        super().__init__(uow)

        self._staff_uow = uow
        self._staff_orders = OrderService(uow)
        self._staff_permissions = PermissionPolicy()

    def process(
        self,
        message: IncomingMessage,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        command = message.command

        if not command.startswith("staff:"):
            return super().process(
                message,
                conversation,
            )

        if message.action_id is None:
            return self._response(
                conversation,
                TextBuilder.build("Utiliza los botones administrativos."),
            )

        user = self._staff_uow.users.get_by_phone(
            message.restaurant_id,
            message.sender,
        )

        if (
            user is None
            or not user.can_use_whatsapp()
            or user.restaurant_id != message.restaurant_id
            or user.phone != message.sender
        ):
            return self._response(
                conversation,
                TextBuilder.build("Operacion no autorizada."),
            )

        parts = command.split(":")

        if len(parts) != 3:
            return self._response(
                conversation,
                TextBuilder.build("Comando administrativo invalido."),
            )

        _, action, identifier = parts

        try:
            order_id = UUID(identifier)
        except ValueError:
            return self._response(
                conversation,
                TextBuilder.build("Identificador de pedido invalido."),
            )

        try:
            if action == "view":
                self._staff_permissions.require_permission(
                    user.role,
                    Permission.ORDER_READ,
                )

                order = self._staff_uow.orders.get_by_id(
                    message.restaurant_id,
                    order_id,
                )

                if order is None:
                    raise NotFoundError(
                        "Pedido",
                        order_id,
                    )

                return self._response(
                    conversation,
                    OrderBuilder.summary(order),
                )

            if action not in {
                "accepted",
                "preparing",
                "ready",
                "dispatched",
                "delivered",
            }:
                return self._response(
                    conversation,
                    TextBuilder.build("Accion administrativa no disponible."),
                )

            order = self._staff_orders.change_status_in_transaction(
                message.restaurant_id,
                order_id,
                OrderStatus(action),
                user.id,
                source="whatsapp",
            )

        except AuthorizationError:
            return self._response(
                conversation,
                TextBuilder.build("No tienes permisos para esta operacion."),
            )

        except NotFoundError:
            return self._response(
                conversation,
                TextBuilder.build("Pedido no encontrado."),
            )

        except ConflictError:
            return self._response(
                conversation,
                TextBuilder.build("El estado del pedido no permite esta operacion."),
            )

        return self._response(
            conversation,
            TextBuilder.build(
                f"Pedido {order.order_number} actualizado.\n"
                f"Estado: {OrderBuilder.status_label(order)}"
            ),
        )
