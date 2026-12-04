from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.domain.entities.cart import Cart
from app.domain.entities.customer import Customer
from app.domain.entities.payment import PaymentMethod
from app.domain.entities.product import Product
from app.domain.entities.user import User
from app.domain.enums.cart_status import CartStatus
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.order_status import OrderStatus
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import (
    AuthorizationError,
    ConflictError,
)
from app.domain.value_objects import Money, PhoneNumber
from app.services.cart_service import CartService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


@pytest.fixture
def context():
    uow = MagicMock()
    uow.__enter__.return_value = uow
    uow.__exit__.return_value = None

    restaurant_id = uuid4()

    customer = Customer(
        id=uuid4(),
        restaurant_id=restaurant_id,
        phone=PhoneNumber("3001234567"),
        full_name="Cliente Prueba",
    )

    product = Product(
        id=uuid4(),
        restaurant_id=restaurant_id,
        category_id=uuid4(),
        name="Hamburguesa",
        price=Money(15000),
        price_verified=True,
    )

    user = User(
        id=uuid4(),
        restaurant_id=restaurant_id,
        role=UserRole.OWNER,
        full_name="Propietario",
        email="owner@example.com",
        password_hash="test-hash",
    )

    method = PaymentMethod(
        id=uuid4(),
        restaurant_id=restaurant_id,
        code="cash",
        name="Efectivo",
    )

    cart = Cart(
        id=uuid4(),
        restaurant_id=restaurant_id,
        customer_id=customer.id,
    )

    uow.customers.get_by_id.return_value = customer
    uow.products.get_by_id.return_value = product
    uow.users.get_by_id.return_value = user

    uow.carts.get_for_update.return_value = cart
    uow.carts.get_by_id.return_value = cart
    uow.carts.get_active_by_customer.return_value = None

    uow.modifiers.list_groups_by_product.return_value = []

    uow.orders.get_by_cart.return_value = None

    uow.payments.get_payment_method.return_value = method
    uow.payments.get_by_idempotency_key.return_value = None
    uow.payments.get_by_refund_key.return_value = None
    uow.payments.list_by_order.return_value = []

    return uow, restaurant_id, customer, product, user, method, cart


def create_order(context):
    uow, rid, customer, product, _, _, cart = context

    cart.add_product(product, quantity=2)

    order = OrderService(uow).checkout(
        rid,
        customer.id,
        cart.id,
        FulfillmentType.PICKUP,
        expected_total=Money(30000),
    )

    uow.orders.get_for_update.return_value = order
    uow.orders.get_by_id.return_value = order
    uow.orders.get_by_cart.return_value = order

    return order


def create_payment(context):
    uow, rid, _, _, user, method, _ = context

    order = create_order(context)

    payment = PaymentService(uow).register_payment(
        rid,
        order.id,
        method.id,
        Money(30000),
        "payment-test",
        user.id,
    )

    uow.payments.get_by_id.return_value = payment
    uow.payments.get_for_update.return_value = payment
    uow.payments.list_by_order.return_value = [payment]

    return payment


def test_create_cart(context):
    uow, rid, customer, _, _, _, _ = context

    cart = CartService(uow).get_or_create(rid, customer.id)

    assert cart.customer_id == customer.id
    assert cart.status == CartStatus.ACTIVE
    uow.carts.add.assert_called_once_with(cart)
    uow.commit.assert_called_once()


def test_reuse_active_cart(context):
    uow, rid, customer, _, _, _, cart = context

    uow.carts.get_active_by_customer.return_value = cart

    assert CartService(uow).get_or_create(rid, customer.id) is cart

    uow.carts.add.assert_not_called()


def test_add_product(context):
    uow, rid, customer, product, _, _, cart = context

    result = CartService(uow).add_product(
        rid,
        customer.id,
        cart.id,
        product.id,
        quantity=2,
    )

    assert result.subtotal == Money(30000)
    uow.commit.assert_called_once()


def test_change_quantity(context):
    uow, rid, customer, product, _, _, cart = context

    item = cart.add_product(product)

    result = CartService(uow).change_quantity(rid, customer.id, cart.id, item.id, 3)

    assert result.subtotal == Money(45000)


def test_remove_item(context):
    uow, rid, customer, product, _, _, cart = context

    item = cart.add_product(product)

    result = CartService(uow).remove_item(rid, customer.id, cart.id, item.id)

    assert result.is_empty


def test_cart_ownership(context):
    uow, rid, _, _, _, _, cart = context

    with pytest.raises(AuthorizationError):
        CartService(uow).get_cart(rid, uuid4(), cart.id)


def test_checkout(context):
    uow, _, _, _, _, _, cart = context

    order = create_order(context)

    assert order.total == Money(30000)
    assert order.status == OrderStatus.PENDING
    assert cart.status == CartStatus.CONVERTED

    uow.orders.add.assert_called_once_with(order)
    uow.events.add_automation.assert_called_once()
    uow.commit.assert_called_once()


def test_checkout_idempotency(context):
    uow, rid, customer, _, _, _, cart = context

    order = create_order(context)

    result = OrderService(uow).checkout(
        rid,
        customer.id,
        cart.id,
        FulfillmentType.PICKUP,
        expected_total=Money(30000),
    )

    assert result is order
    uow.orders.add.assert_called_once()


def test_empty_checkout(context):
    uow, rid, customer, _, _, _, cart = context

    with pytest.raises(ConflictError):
        OrderService(uow).checkout(
            rid,
            customer.id,
            cart.id,
            FulfillmentType.PICKUP,
            expected_total=Money.zero(),
        )

    uow.commit.assert_not_called()


def test_checkout_total_changed(context):
    uow, rid, customer, product, _, _, cart = context

    cart.add_product(product)

    with pytest.raises(ConflictError):
        OrderService(uow).checkout(
            rid,
            customer.id,
            cart.id,
            FulfillmentType.PICKUP,
            expected_total=Money(10000),
        )

    uow.orders.add.assert_not_called()


def test_order_acceptance(context):
    uow, rid, _, _, user, _, _ = context

    order = create_order(context)

    result = OrderService(uow).change_status(
        rid, order.id, OrderStatus.ACCEPTED, user.id
    )

    assert result.status == OrderStatus.ACCEPTED
    assert len(result.history) == 2


def test_order_permission_denied(context):
    uow, rid, _, _, user, _, _ = context

    order = create_order(context)
    user.role = UserRole.KITCHEN

    with pytest.raises(AuthorizationError):
        OrderService(uow).change_status(rid, order.id, OrderStatus.ACCEPTED, user.id)


def test_customer_cancellation(context):
    uow, rid, customer, _, _, _, _ = context

    order = create_order(context)

    result = OrderService(uow).cancel_by_customer(
        rid, customer.id, order.id, "Cambio de planes"
    )

    assert result.status == OrderStatus.CANCELLED


def test_register_payment(context):
    uow, _, _, _, _, _, _ = context

    payment = create_payment(context)

    assert payment.status == PaymentStatus.PENDING
    assert payment.amount == Money(30000)
    uow.payments.add.assert_called_once_with(payment)


def test_prevent_overpayment(context):
    uow, rid, _, _, user, method, _ = context

    order = create_order(context)

    with pytest.raises(ConflictError):
        PaymentService(uow).register_payment(
            rid,
            order.id,
            method.id,
            Money(40000),
            "overpayment",
            user.id,
        )


def test_confirm_cash_payment(context):
    uow, rid, _, _, user, _, _ = context

    payment = create_payment(context)

    result = PaymentService(uow).confirm_payment(
        rid,
        payment.id,
        user.id,
        received_amount=Money(50000),
    )

    assert result.status == PaymentStatus.CONFIRMED
    assert result.change_amount == Money(20000)


def test_payment_idempotency(context):
    uow, rid, _, _, user, method, _ = context

    payment = create_payment(context)

    uow.payments.get_by_idempotency_key.return_value = payment

    result = PaymentService(uow).register_payment(
        rid,
        payment.order_id,
        method.id,
        Money(30000),
        "payment-test",
        user.id,
    )

    assert result is payment
    uow.payments.add.assert_called_once()


def test_refund_flow(context):
    uow, rid, _, _, user, _, _ = context

    payment = create_payment(context)

    service = PaymentService(uow)

    service.confirm_payment(
        rid,
        payment.id,
        user.id,
        received_amount=Money(30000),
    )

    refund = service.request_refund(
        rid,
        payment.id,
        user.id,
        Money(10000),
        "Devolucion parcial",
        "refund-test",
    )

    result = service.confirm_refund(
        rid,
        payment.id,
        refund.id,
        user.id,
    )

    assert result.is_confirmed
    assert payment.status == PaymentStatus.PARTIALLY_REFUNDED
    assert payment.net_paid_amount == Money(20000)


@pytest.mark.parametrize(
    ("code", "name"),
    [("NEQUI", "Nequi"), ("DAVIPLATA", "Daviplata")],
)
def test_admin_create_payment_method(context, code, name):
    uow, rid, _, _, user, _, _ = context

    uow.payments.get_method_by_code.return_value = None

    result = PaymentService(uow).create_method(
        rid,
        user.id,
        code=code,
        name=name,
        instructions="Numero de prueba",
        requires_reference=True,
        requires_receipt=True,
    )

    assert result.restaurant_id == rid
    assert result.code == code.lower()
    assert result.name == name
    assert result.active is True
    assert result.requires_reference is True
    assert result.requires_receipt is True

    uow.payments.add_payment_method.assert_called_once_with(result)
    uow.commit.assert_called_once()


def test_admin_duplicate_payment_method(context):
    uow, rid, _, _, user, method, _ = context

    uow.payments.get_method_by_code.return_value = method

    with pytest.raises(ConflictError):
        PaymentService(uow).create_method(
            rid,
            user.id,
            code=method.code,
            name="Metodo duplicado",
        )

    uow.payments.add_payment_method.assert_not_called()
    uow.commit.assert_not_called()


def test_admin_update_payment_method(context):
    uow, rid, _, _, user, method, _ = context

    result = PaymentService(uow).update_method(
        rid,
        method.id,
        user.id,
        name="Efectivo actualizado",
        description="Pago presencial",
        instructions="Pagar al recibir",
        requires_reference=False,
        requires_receipt=False,
    )

    assert result.id == method.id
    assert result.restaurant_id == rid
    assert result.code == method.code
    assert result.name == "Efectivo actualizado"
    assert result.instructions == "Pagar al recibir"
    assert result.active == method.active

    uow.payments.update_payment_method.assert_called_once_with(result)
    uow.commit.assert_called_once()


@pytest.mark.parametrize("active", [True, False])
def test_admin_change_payment_method_status(context, active):
    uow, rid, _, _, user, method, _ = context

    method.active = not active

    result = PaymentService(uow).set_method_active(
        rid,
        method.id,
        user.id,
        active=active,
    )

    assert result.active is active

    uow.payments.update_payment_method.assert_called_once_with(result)
    uow.commit.assert_called_once()


def test_admin_payment_method_status_idempotency(context):
    uow, rid, _, _, user, method, _ = context

    result = PaymentService(uow).set_method_active(
        rid,
        method.id,
        user.id,
        active=True,
    )

    assert result.active is True

    uow.payments.update_payment_method.assert_not_called()
    uow.commit.assert_not_called()


def test_admin_list_all_payment_methods(context):
    uow, rid, _, _, user, method, _ = context

    inactive = PaymentMethod(
        id=uuid4(),
        restaurant_id=rid,
        code="nequi",
        name="Nequi",
        active=False,
    )

    uow.payments.list_payment_methods.return_value = [
        method,
        inactive,
    ]

    result = PaymentService(uow).list_admin_methods(
        rid,
        user.id,
    )

    assert len(result) == 2
    assert any(not item.active for item in result)

    uow.payments.list_payment_methods.assert_called_once_with(
        rid,
        active_only=False,
    )


def test_operational_payment_methods_remain_active_only(context):
    uow, rid, _, _, _, method, _ = context

    uow.payments.list_payment_methods.return_value = [method]

    result = PaymentService(uow).list_methods(rid)

    assert result == [method]

    uow.payments.list_payment_methods.assert_called_once_with(
        rid,
        active_only=True,
    )


def test_admin_payment_method_permission_denied(context):
    uow, rid, _, _, user, _, _ = context

    user.role = UserRole.KITCHEN

    with pytest.raises(AuthorizationError):
        PaymentService(uow).create_method(
            rid,
            user.id,
            code="nequi",
            name="Nequi",
        )

    uow.payments.add_payment_method.assert_not_called()
    uow.commit.assert_not_called()


def test_admin_payment_method_other_restaurant(context):
    from app.domain.exceptions import NotFoundError

    uow, rid, _, _, user, _, _ = context

    foreign_method_id = uuid4()

    uow.payments.get_payment_method.return_value = None

    with pytest.raises(NotFoundError):
        PaymentService(uow).get_method(
            rid,
            foreign_method_id,
            user.id,
        )

    uow.payments.get_payment_method.assert_called_once_with(
        rid,
        foreign_method_id,
    )


def test_inactive_method_rejects_new_payment(context):
    uow, rid, _, _, user, method, _ = context

    order = create_order(context)
    method.deactivate()

    with pytest.raises(ConflictError):
        PaymentService(uow).register_payment(
            rid,
            order.id,
            method.id,
            Money(30000),
            "inactive-method-test",
            user.id,
        )

    uow.payments.add.assert_not_called()


def test_pending_payment_survives_method_deactivation(context):
    uow, rid, _, _, user, method, _ = context

    payment = create_payment(context)
    method.deactivate()

    result = PaymentService(uow).confirm_payment(
        rid,
        payment.id,
        user.id,
        received_amount=Money(30000),
    )

    assert result.status == PaymentStatus.CONFIRMED
