from uuid import UUID, uuid4

from app.core.order_permissions import OrderPermissionPolicy
from app.core.permissions import PermissionPolicy
from app.domain.entities.event import AutomationEvent
from app.domain.entities.order import Order
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.sales_channel import SalesChannel
from app.domain.exceptions import (
    AuthorizationError,
    ConflictError,
    NotFoundError,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Address, Money
from app.services.cart_service import CartService
from app.services.modifier_service import ModifierService


class OrderService:
    """Creacion y administracion transaccional de pedidos."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._carts = CartService(uow)
        self._modifiers = ModifierService(uow)
        self._permissions = OrderPermissionPolicy(PermissionPolicy())

    def _get_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        *,
        for_update: bool = False,
    ) -> Order:
        repository = self._uow.orders

        order = (
            repository.get_for_update(restaurant_id, order_id)
            if for_update
            else repository.get_by_id(restaurant_id, order_id)
        )

        if order is None:
            raise NotFoundError("Pedido", order_id)

        return order

    def _publish_event(
        self,
        order: Order,
        event_type: str,
    ) -> None:
        event = AutomationEvent(
            id=uuid4(),
            restaurant_id=order.restaurant_id,
            event_type=event_type,
            aggregate_type="order",
            aggregate_id=order.id,
            idempotency_key=(f"order:{order.id}:{event_type}:{order.status.value}"),
            payload={
                "order_id": str(order.id),
                "order_number": order.order_number,
                "status": order.status.value,
            },
        )

        self._uow.events.add_automation(event)

    def checkout(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        fulfillment_type: FulfillmentType,
        *,
        expected_total: Money,
        sales_channel: SalesChannel = SalesChannel.WHATSAPP,
        delivery_address: Address | None = None,
        delivery_fee: Money | None = None,
        discount: Money | None = None,
    ) -> Order:
        with self._uow:
            result = self.checkout_in_transaction(
                restaurant_id,
                customer_id,
                cart_id,
                fulfillment_type,
                expected_total=expected_total,
                sales_channel=sales_channel,
                delivery_address=delivery_address,
                delivery_fee=delivery_fee,
                discount=discount,
            )
            self._uow.commit()
            return result

    def checkout_in_transaction(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        cart_id: UUID,
        fulfillment_type: FulfillmentType,
        *,
        expected_total: Money,
        sales_channel: SalesChannel = SalesChannel.WHATSAPP,
        delivery_address: Address | None = None,
        delivery_fee: Money | None = None,
        discount: Money | None = None,
    ) -> Order:
        cart = self._carts.get_in_transaction(
            restaurant_id,
            customer_id,
            cart_id,
            for_update=True,
        )

        existing = self._uow.orders.get_by_cart(restaurant_id, cart_id)

        if existing is not None:
            if (
                existing.customer_id != customer_id
                or existing.fulfillment_type != fulfillment_type
                or existing.sales_channel != sales_channel
                or existing.delivery_address != delivery_address
                or existing.delivery_fee != (delivery_fee or Money.zero())
                or existing.discount != (discount or Money.zero())
                or existing.total != expected_total
            ):
                raise ConflictError(
                    "El carrito ya corresponde a otro pedido.",
                    code="CHECKOUT_CONFLICT",
                )

            return existing

        cart.ensure_checkout_allowed()

        customer = self._uow.customers.get_by_id(restaurant_id, customer_id)

        if customer is None:
            raise NotFoundError("Cliente", customer_id)

        for item in cart.items:
            product = self._uow.products.get_by_id(restaurant_id, item.product_id)

            if product is None:
                raise NotFoundError("Producto", item.product_id)

            product.ensure_sellable()

            selections = tuple(
                (modifier.modifier_id, modifier.quantity) for modifier in item.modifiers
            )

            modifiers = self._modifiers.validate_in_transaction(
                restaurant_id,
                item.product_id,
                selections,
            )

            prices = {modifier.id: modifier.extra_price for modifier, _ in modifiers}

            if product.price != item.unit_price or any(
                prices[modifier.modifier_id] != modifier.unit_price
                for modifier in item.modifiers
            ):
                raise ConflictError(
                    "Los precios cambiaron. Actualice el carrito.",
                    code="CART_PRICE_CHANGED",
                )

        order = Order.from_cart(
            cart=cart,
            customer=customer,
            order_number=f"DJ-{uuid4().hex.upper()}",
            fulfillment_type=fulfillment_type,
            sales_channel=sales_channel,
            delivery_address=delivery_address,
            delivery_fee=delivery_fee,
            discount=discount,
        )

        if order.total != expected_total:
            raise ConflictError(
                "El total cambio. Confirme nuevamente.",
                code="CHECKOUT_TOTAL_CHANGED",
            )

        self._uow.orders.add(order)

        cart.mark_converted()
        self._uow.carts.update(cart)

        self._publish_event(order, "order.created")

        return order

    def get_customer_order(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        order_id: UUID,
    ) -> Order:
        with self._uow:
            result = self.get_customer_order_in_transaction(
                restaurant_id, customer_id, order_id
            )
            return result

    def get_customer_order_in_transaction(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        order_id: UUID,
    ) -> Order:
        order = self._get_order(restaurant_id, order_id)

        if order.customer_id != customer_id:
            raise AuthorizationError("El pedido no pertenece al cliente.")

        return order

    def list_customer_orders(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        with self._uow:
            result = self.list_customer_orders_in_transaction(
                restaurant_id, customer_id, limit=limit, offset=offset
            )
            return result

    def list_customer_orders_in_transaction(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        return self._uow.orders.list_by_customer(
            restaurant_id,
            customer_id,
            limit=limit,
            offset=offset,
        )

    def change_status(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        target: OrderStatus,
        user_id: UUID,
        *,
        reason: str | None = None,
    ) -> Order:
        with self._uow:
            order = self.change_status_in_transaction(
                restaurant_id,
                order_id,
                target,
                user_id,
                reason=reason,
            )

            self._uow.commit()

            return order

    def change_status_in_transaction(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        target: OrderStatus,
        user_id: UUID,
        *,
        reason: str | None = None,
        source: str = "staff",
    ) -> Order:
        user = self._uow.users.get_by_id(
            restaurant_id,
            user_id,
        )

        if user is None:
            raise AuthorizationError("Empleado no autorizado.")

        user.ensure_active()

        self._permissions.require_transition(
            user.role,
            target,
        )

        order = self._get_order(
            restaurant_id,
            order_id,
            for_update=True,
        )

        if order.status == target:
            return order

        order.transition_to(
            target,
            actor_type="staff",
            source=source,
            changed_by_user_id=user.id,
            reason=reason,
        )

        self._uow.orders.update(order)

        self._publish_event(
            order,
            "order.status_changed",
        )

        return order

    def cancel_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        order_id: UUID,
        reason: str,
    ) -> Order:
        with self._uow:
            order = self._get_order(
                restaurant_id,
                order_id,
                for_update=True,
            )

            if order.customer_id != customer_id:
                raise AuthorizationError("El pedido no pertenece al cliente.")

            if order.status == OrderStatus.CANCELLED:
                return order

            order.cancel_by_customer(reason)

            self._uow.orders.update(order)

            self._publish_event(order, "order.status_changed")

            self._uow.commit()

            return order

    def get_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> Order:
        with self._uow:
            return self._get_order(restaurant_id, order_id)

    def list_orders(
        self,
        restaurant_id: UUID,
        *,
        status: OrderStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        with self._uow:
            return self._uow.orders.list_by_restaurant(
                restaurant_id,
                status=status,
                limit=limit,
                offset=offset,
            )
