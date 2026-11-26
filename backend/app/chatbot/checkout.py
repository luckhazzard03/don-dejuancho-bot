from uuid import UUID

from app.chatbot.commerce import ChatbotCommerce
from app.domain.entities.conversation import ConversationSession
from app.domain.entities.order import Order
from app.domain.entities.payment import Payment, PaymentMethod
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Money
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


class ChatbotCheckout:
    """Checkout comercial dentro de una transaccion activa."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._commerce = ChatbotCommerce(uow)
        self._orders = OrderService(uow)
        self._payments = PaymentService(uow)

    def payment_methods(
        self,
        restaurant_id: UUID,
    ) -> list[PaymentMethod]:
        return self._payments.list_methods_in_transaction(restaurant_id)

    def payment_method(
        self,
        restaurant_id: UUID,
        method_id: UUID,
    ) -> PaymentMethod:
        method = self._uow.payments.get_payment_method(
            restaurant_id,
            method_id,
        )

        if method is None:
            raise NotFoundError("Metodo de pago", method_id)

        method.ensure_active()

        return method

    def confirm_pickup(
        self,
        conversation: ConversationSession,
        cart_id: UUID,
        method_id: UUID,
        expected_total: Money,
    ) -> tuple[Order, Payment | None]:
        cart = self._commerce.get_cart(conversation)

        if cart.id != cart_id:
            raise ConflictError(
                "El carrito cambio. Confirma nuevamente.",
                code="CHECKOUT_CART_CHANGED",
            )

        method = self.payment_method(
            conversation.restaurant_id,
            method_id,
        )

        order = self._orders.checkout_in_transaction(
            restaurant_id=conversation.restaurant_id,
            customer_id=cart.customer_id,
            cart_id=cart.id,
            fulfillment_type=FulfillmentType.PICKUP,
            expected_total=expected_total,
        )

        payment = None

        if not order.total.is_zero():
            key = f"chatbot:payment:{order.id}"

            payment = self._uow.payments.get_by_idempotency_key(
                conversation.restaurant_id,
                key,
            )

            if payment is None:
                payment = Payment.create(
                    restaurant_id=conversation.restaurant_id,
                    order_id=order.id,
                    method=method,
                    amount=order.total,
                    idempotency_key=key,
                )

                self._uow.payments.add(payment)

            elif (
                payment.order_id != order.id
                or payment.payment_method_id != method.id
                or payment.amount != order.total
            ):
                raise ConflictError(
                    "El pedido tiene otro pago asociado.",
                    code="CHECKOUT_PAYMENT_CONFLICT",
                )

        conversation.detach_cart()

        return order, payment

    def list_orders(
        self,
        conversation: ConversationSession,
        offset: int = 0,
    ) -> list[Order]:
        if conversation.customer_id is None:
            return []

        return self._orders.list_customer_orders_in_transaction(
            conversation.restaurant_id,
            conversation.customer_id,
            limit=9,
            offset=offset,
        )

    def get_order(
        self,
        conversation: ConversationSession,
        order_id: UUID,
    ) -> Order:
        if conversation.customer_id is None:
            raise NotFoundError("Pedido", order_id)

        return self._orders.get_customer_order_in_transaction(
            conversation.restaurant_id,
            conversation.customer_id,
            order_id,
        )
