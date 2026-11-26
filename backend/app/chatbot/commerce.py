from uuid import UUID

from app.domain.entities.cart import Cart
from app.domain.entities.conversation import ConversationSession
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.cart_service import CartService
from app.services.customer_service import CustomerService
from app.services.modifier_service import ModifierService


class ChatbotCommerce:
    """Operaciones comerciales dentro de una transaccion activa."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._customers = CustomerService(uow)
        self._carts = CartService(uow)
        self._modifiers = ModifierService(uow)

    def get_cart(
        self,
        conversation: ConversationSession,
    ) -> Cart:
        customer = self._customers.get_or_create_in_transaction(
            conversation.restaurant_id,
            conversation.phone.value,
        )

        conversation.attach_customer(customer)

        cart = self._carts.get_or_create_in_transaction(
            conversation.restaurant_id,
            customer.id,
        )

        if conversation.cart_id != cart.id:
            conversation.detach_cart()

        conversation.attach_cart(cart)

        return cart

    def add_product(
        self,
        conversation: ConversationSession,
        product_id: UUID,
        quantity: int,
        selections: tuple[tuple[UUID, int], ...] = (),
    ) -> Cart:
        cart = self.get_cart(conversation)

        return self._carts.add_product_in_transaction(
            conversation.restaurant_id,
            cart.customer_id,
            cart.id,
            product_id,
            quantity=quantity,
            selections=selections,
        )

    def remove_item(
        self,
        conversation: ConversationSession,
        item_id: UUID,
    ) -> Cart:
        cart = self.get_cart(conversation)

        return self._carts.remove_item_in_transaction(
            conversation.restaurant_id,
            cart.customer_id,
            cart.id,
            item_id,
        )

    def clear_cart(
        self,
        conversation: ConversationSession,
    ) -> Cart:
        cart = self.get_cart(conversation)

        return self._carts.clear_in_transaction(
            conversation.restaurant_id,
            cart.customer_id,
            cart.id,
        )

    def modifier_options(
        self,
        restaurant_id: UUID,
        product_id: UUID,
    ):
        return self._modifiers.list_options_in_transaction(
            restaurant_id,
            product_id,
        )
