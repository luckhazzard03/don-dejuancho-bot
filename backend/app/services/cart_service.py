from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.domain.entities.cart import Cart
from app.domain.exceptions import (
    AuthorizationError,
    NotFoundError,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.services.modifier_service import ModifierService


class CartService:
    """Gestion transaccional de carritos."""

    CART_DURATION_HOURS = 24

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._modifiers = ModifierService(uow)

    def _ensure_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> None:
        restaurant = self._uow.restaurants.get_by_id(restaurant_id)

        if restaurant is None:
            raise NotFoundError("Restaurante", restaurant_id)

        restaurant.ensure_active()

        customer = self._uow.customers.get_by_id(restaurant_id, customer_id)

        if customer is None:
            raise NotFoundError("Cliente", customer_id)

        customer.ensure_active()

    def get_or_create(self, restaurant_id: UUID, customer_id: UUID) -> Cart:
        with self._uow:
            result = self.get_or_create_in_transaction(restaurant_id, customer_id)
            self._uow.commit()
            return result

    def get_or_create_in_transaction(
        self, restaurant_id: UUID, customer_id: UUID
    ) -> Cart:
        self._ensure_customer(restaurant_id, customer_id)
        cart = self._uow.carts.get_active_by_customer(
            restaurant_id, customer_id, for_update=True
        )
        if cart is not None:
            if not cart.is_expired():
                return cart
            cart.expire()
            self._uow.carts.update(cart)
        cart = Cart(
            id=uuid4(),
            restaurant_id=restaurant_id,
            customer_id=customer_id,
            expires_at=datetime.now(UTC) + timedelta(hours=self.CART_DURATION_HOURS),
        )
        self._uow.carts.add(cart)
        return cart

    def get_in_transaction(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        *,
        for_update: bool = False,
    ) -> Cart:
        self._ensure_customer(restaurant_id, customer_id)

        repository = self._uow.carts

        cart = (
            repository.get_for_update(restaurant_id, cart_id)
            if for_update
            else repository.get_by_id(restaurant_id, cart_id)
        )

        if cart is None:
            raise NotFoundError("Carrito", cart_id)

        if cart.customer_id != customer_id:
            raise AuthorizationError("El carrito no pertenece al cliente.")

        return cart

    def get_cart(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
    ) -> Cart:
        with self._uow:
            return self.get_in_transaction(restaurant_id, customer_id, cart_id)

    def add_product(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        product_id: UUID,
        quantity: int = 1,
        selections: tuple[tuple[UUID, int], ...] = (),
        notes: str | None = None,
    ) -> Cart:
        with self._uow:
            result = self.add_product_in_transaction(
                restaurant_id,
                customer_id,
                cart_id,
                product_id,
                quantity,
                selections,
                notes,
            )
            self._uow.commit()
            return result

    def add_product_in_transaction(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        product_id: UUID,
        quantity: int = 1,
        selections: tuple[tuple[UUID, int], ...] = (),
        notes: str | None = None,
    ) -> Cart:
        cart = self.get_in_transaction(
            restaurant_id, customer_id, cart_id, for_update=True
        )
        cart.ensure_active()
        product = self._uow.products.get_by_id(restaurant_id, product_id)
        if product is None:
            raise NotFoundError("Producto", product_id)
        modifiers = self._modifiers.validate_in_transaction(
            restaurant_id, product_id, selections
        )
        cart.add_product(
            product=product, quantity=quantity, modifiers=modifiers, notes=notes
        )
        self._uow.carts.update(cart)
        return cart

    def change_quantity(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        item_id: UUID,
        quantity: int,
    ) -> Cart:
        with self._uow:
            cart = self.get_in_transaction(
                restaurant_id,
                customer_id,
                cart_id,
                for_update=True,
            )

            cart.change_quantity(item_id, quantity)

            self._uow.carts.update(cart)
            self._uow.commit()

            return cart

    def remove_item(
        self, restaurant_id: UUID, customer_id: UUID, cart_id: UUID, item_id: UUID
    ) -> Cart:
        with self._uow:
            result = self.remove_item_in_transaction(
                restaurant_id, customer_id, cart_id, item_id
            )
            self._uow.commit()
            return result

    def remove_item_in_transaction(
        self, restaurant_id: UUID, customer_id: UUID, cart_id: UUID, item_id: UUID
    ) -> Cart:
        cart = self.get_in_transaction(
            restaurant_id, customer_id, cart_id, for_update=True
        )
        cart.remove_item(item_id)
        self._uow.carts.update(cart)
        return cart

    def clear(self, restaurant_id: UUID, customer_id: UUID, cart_id: UUID) -> Cart:
        with self._uow:
            result = self.clear_in_transaction(restaurant_id, customer_id, cart_id)
            self._uow.commit()
            return result

    def clear_in_transaction(
        self, restaurant_id: UUID, customer_id: UUID, cart_id: UUID
    ) -> Cart:
        cart = self.get_in_transaction(
            restaurant_id, customer_id, cart_id, for_update=True
        )
        cart.clear()
        self._uow.carts.update(cart)
        return cart

    def cancel(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
    ) -> Cart:
        with self._uow:
            cart = self.get_in_transaction(
                restaurant_id,
                customer_id,
                cart_id,
                for_update=True,
            )

            cart.cancel()

            self._uow.carts.update(cart)
            self._uow.commit()

            return cart
