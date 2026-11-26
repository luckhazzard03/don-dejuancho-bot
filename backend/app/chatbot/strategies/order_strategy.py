from uuid import UUID, uuid4

from app.chatbot.builders.button_builder import ButtonBuilder
from app.chatbot.builders.list_builder import ListBuilder
from app.chatbot.builders.order_builder import OrderBuilder
from app.chatbot.builders.receipt_builder import ReceiptBuilder
from app.chatbot.builders.text_builder import TextBuilder
from app.chatbot.cart_fingerprint import CartFingerprint
from app.chatbot.checkout import ChatbotCheckout
from app.chatbot.context import IncomingMessage
from app.chatbot.responses import ChatbotResponse
from app.chatbot.strategies.commercial_strategy import (
    CommercialStrategy,
)
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Money


class OrderStrategy(CommercialStrategy):
    """Gestion conversacional de pedidos y checkout."""

    def __init__(self, uow: UnitOfWork) -> None:
        super().__init__(uow)
        self._uow = uow
        self._checkout = ChatbotCheckout(uow)

    def _start_checkout(
        self,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        cart = self._commerce.get_cart(conversation)

        if cart.is_empty:
            return self._cart(conversation)

        conversation.clear_context()
        conversation.update_context(
            checkout_cart_id=str(cart.id),
        )

        conversation.change_state(ConversationState.SELECT_FULFILLMENT)

        return self._response(
            conversation,
            ButtonBuilder.build(
                "Como deseas recibir tu pedido?",
                [
                    ("pickup", "Recoger en local"),
                    ("delivery", "Domicilio"),
                    ("cart", "Volver al carrito"),
                ],
            ),
        )

    def _select_pickup(
        self,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        conversation.update_context(fulfillment_type="pickup")

        customer = self._uow.customers.get_by_id(
            conversation.restaurant_id,
            conversation.customer_id,
        )

        if customer is None or not customer.can_place_order:
            conversation.change_state(ConversationState.ENTER_NAME)

            return self._response(
                conversation,
                TextBuilder.build("Escribe tu nombre completo."),
            )

        return self._payment_methods(conversation)

    def _payment_methods(
        self,
        conversation: ConversationSession,
        offset: int = 0,
    ) -> ChatbotResponse:
        methods = self._checkout.payment_methods(conversation.restaurant_id)

        if not methods:
            return self._response(
                conversation,
                TextBuilder.build(
                    "No hay metodos de pago disponibles. "
                    "Escribe asesor para recibir ayuda."
                ),
            )

        rows = [
            (
                f"payment:{method.id}",
                method.name[:24],
                (method.description or "")[:72],
            )
            for method in methods[offset : offset + 8]
        ]

        if len(methods) > offset + 8:
            rows.append(
                (
                    f"payments:{offset + 8}",
                    "Siguiente pagina",
                    "",
                )
            )

        rows.append(("cart", "Volver al carrito", ""))

        conversation.change_state(ConversationState.SELECT_PAYMENT)

        return self._response(
            conversation,
            ListBuilder.build(
                "Selecciona tu metodo de pago.",
                "Ver metodos",
                "Metodos de pago",
                rows,
            ),
        )

    def _confirm_summary(
        self,
        conversation: ConversationSession,
        method_id: UUID,
    ) -> ChatbotResponse:
        method = self._checkout.payment_method(
            conversation.restaurant_id,
            method_id,
        )

        cart = self._commerce.get_cart(conversation)

        if cart.is_empty or str(cart.id) != conversation.get_context_value(
            "checkout_cart_id"
        ):
            return self._cart(conversation)

        confirmation = uuid4().hex

        conversation.update_context(
            payment_method_id=str(method.id),
            expected_total=str(cart.subtotal.amount),
            cart_fingerprint=CartFingerprint.calculate(cart),
            confirmation_token=confirmation,
        )

        conversation.change_state(ConversationState.CONFIRM_ORDER)

        return self._response(
            conversation,
            ReceiptBuilder.cart_summary(cart),
            ButtonBuilder.build(
                f"Entrega: Recoger en restaurante\n"
                f"Pago: {method.name}\n"
                f"Total: ${cart.subtotal.amount:,.2f} COP\n\n"
                "Confirmas tu pedido?",
                [
                    (
                        f"confirm_order:{confirmation}",
                        "Confirmar pedido",
                    ),
                    ("cart", "Modificar carrito"),
                ],
            ),
        )

    def _create_order(
        self,
        conversation: ConversationSession,
        token: str,
    ) -> ChatbotResponse:
        if token != conversation.get_context_value("confirmation_token"):
            return self._response(
                conversation,
                TextBuilder.build(
                    "Confirmacion vencida. Consulta nuevamente tu carrito."
                ),
            )

        cart = self._commerce.get_cart(conversation)

        if CartFingerprint.calculate(cart) != (
            conversation.get_context_value("cart_fingerprint")
        ):
            response = self._cart(conversation)

            return self._response(
                conversation,
                TextBuilder.build(
                    "Tu carrito cambio. Revisa los productos "
                    "y confirma nuevamente el pedido."
                ),
                *response.messages,
            )

        order, payment = self._checkout.confirm_pickup(
            conversation=conversation,
            cart_id=UUID(conversation.get_context_value("checkout_cart_id")),
            method_id=UUID(conversation.get_context_value("payment_method_id")),
            expected_total=Money(conversation.get_context_value("expected_total")),
        )

        conversation.clear_context()
        conversation.update_context(
            order_id=str(order.id),
            payment_id=str(payment.id) if payment else None,
        )

        conversation.change_state(ConversationState.ORDER_CREATED)

        return self._response(
            conversation,
            OrderBuilder.summary(order),
            OrderBuilder.created(order),
        )

    def _list_orders(
        self,
        conversation: ConversationSession,
        offset: int = 0,
    ) -> ChatbotResponse:
        orders = self._checkout.list_orders(
            conversation,
            offset,
        )

        if not orders:
            return self._response(
                conversation,
                TextBuilder.build("No tienes pedidos para consultar."),
            )

        rows = [
            (
                f"order:{order.id}",
                f"Pedido {order.order_number[-8:]}",
                OrderBuilder.status_label(order),
            )
            for order in orders[:8]
        ]

        if len(orders) > 8:
            rows.append(
                (
                    f"orders:{offset + 8}",
                    "Siguiente pagina",
                    "",
                )
            )

        rows.append(("inicio", "Menu principal", ""))

        conversation.clear_context()
        conversation.change_state(ConversationState.ORDER_TRACKING)

        return self._response(
            conversation,
            ListBuilder.build(
                "Consulta el estado de tus pedidos.",
                "Ver pedidos",
                "Mis pedidos",
                rows,
            ),
        )

    def process(
        self,
        message: IncomingMessage,
        conversation: ConversationSession,
    ) -> ChatbotResponse:
        if not conversation.can_automate:
            return super().process(message, conversation)

        command = message.command
        state = conversation.state

        if command in {
            "inicio",
            "hola",
            "buenas",
            "principal",
            "menu",
            "cart",
            "support",
            "asesor",
            "ayuda",
        }:
            return super().process(message, conversation)

        if command == "checkout" and state == ConversationState.CART_SUMMARY:
            return self._start_checkout(conversation)

        if command == "orders":
            return self._list_orders(conversation)

        if state == ConversationState.SELECT_FULFILLMENT:
            if command == "pickup":
                return self._select_pickup(conversation)

            if command == "delivery":
                return self._response(
                    conversation,
                    ButtonBuilder.build(
                        "Los domicilios requieren confirmacion de cobertura y tarifa.",
                        [
                            ("support", "Hablar con asesor"),
                            ("pickup", "Recoger en local"),
                            ("cart", "Volver al carrito"),
                        ],
                    ),
                )

        if state == ConversationState.ENTER_NAME:
            name = message.text.strip()

            if (
                message.action_id is not None
                or not 2 <= len(name) <= 150
                or not any(char.isalpha() for char in name)
            ):
                return self._response(
                    conversation,
                    TextBuilder.build("Escribe un nombre valido."),
                )

            customer = self._uow.customers.get_by_id(
                conversation.restaurant_id,
                conversation.customer_id,
            )

            if customer is None:
                return self._start_checkout(conversation)

            customer.change_name(name)
            self._uow.customers.update(customer)

            return self._payment_methods(conversation)

        if state == ConversationState.SELECT_PAYMENT:
            if command.startswith("payment:"):
                try:
                    method_id = UUID(command.split(":", 1)[1])
                except ValueError:
                    return self._payment_methods(conversation)

                return self._confirm_summary(
                    conversation,
                    method_id,
                )

            if command.startswith("payments:"):
                try:
                    offset = self._parse_offset(command)
                except ValueError:
                    offset = 0

                return self._payment_methods(conversation, offset)

        if state == ConversationState.CONFIRM_ORDER and command.startswith(
            "confirm_order:"
        ):
            return self._create_order(
                conversation,
                command.split(":", 1)[1],
            )

        if state == ConversationState.ORDER_TRACKING and command.startswith("orders:"):
            try:
                offset = self._parse_offset(command)
            except ValueError:
                offset = 0

            return self._list_orders(conversation, offset)

        if state in {
            ConversationState.ORDER_TRACKING,
            ConversationState.ORDER_CREATED,
        } and command.startswith("order:"):
            try:
                order_id = UUID(command.split(":", 1)[1])
            except ValueError:
                return self._list_orders(conversation)

            order = self._checkout.get_order(
                conversation,
                order_id,
            )

            return self._response(
                conversation,
                OrderBuilder.summary(order),
                ButtonBuilder.build(
                    "Que deseas hacer?",
                    [
                        ("orders", "Mis pedidos"),
                        ("inicio", "Menu principal"),
                    ],
                ),
            )

        return super().process(message, conversation)

    @staticmethod
    def _parse_offset(command: str) -> int:
        offset = int(command.split(":", 1)[1])

        if not 0 <= offset <= 10000:
            raise ValueError("Pagina invalida.")

        return offset
