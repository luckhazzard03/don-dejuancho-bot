from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.service_dependencies import (
    get_cart_service,
    get_order_service,
    get_payment_service,
)
from app.api.staff_dependencies import get_current_user
from app.api.v1.router import api_router
from app.core.exceptions import register_exception_handlers
from app.domain.entities.cart import Cart
from app.domain.entities.customer import Customer
from app.domain.entities.order import Order
from app.domain.entities.payment import Payment, PaymentMethod
from app.domain.entities.product import Product
from app.domain.entities.user import User
from app.domain.enums.fulfillment_type import FulfillmentType
from app.domain.enums.user_role import UserRole
from app.domain.value_objects import Money, PhoneNumber
from app.services.cart_service import CartService
from app.services.order_service import OrderService
from app.services.payment_service import PaymentService


@pytest.fixture
def user():
    return User(
        id=uuid4(),
        restaurant_id=uuid4(),
        full_name="Administrador",
        email="admin@example.com",
        password_hash="test-hash",
        role=UserRole.OWNER,
    )


@pytest.fixture
def customer(user):
    return Customer(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        phone=PhoneNumber("3001234567"),
        full_name="Cliente prueba",
    )


@pytest.fixture
def cart(user, customer):
    return Cart(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        customer_id=customer.id,
    )


@pytest.fixture
def product(user):
    return Product(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        category_id=uuid4(),
        name="Hamburguesa",
        price=Money(15000),
        price_verified=True,
    )


@pytest.fixture
def order(cart, customer, product):
    cart.add_product(product, quantity=2)

    return Order.from_cart(
        cart=cart,
        customer=customer,
        order_number="DJ-TEST-001",
        fulfillment_type=FulfillmentType.PICKUP,
    )


@pytest.fixture
def method(user):
    return PaymentMethod(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        code="cash",
        name="Efectivo",
    )


@pytest.fixture
def payment(user, order, method):
    return Payment.create(
        restaurant_id=user.restaurant_id,
        order_id=order.id,
        method=method,
        amount=Money(30000),
        idempotency_key="payment-test-001",
    )


@pytest.fixture
def cart_service(cart):
    service = create_autospec(CartService, instance=True)

    for name in (
        "get_or_create",
        "get_cart",
        "add_product",
        "change_quantity",
        "remove_item",
        "clear",
        "cancel",
    ):
        getattr(service, name).return_value = cart

    return service


@pytest.fixture
def order_service(order):
    service = create_autospec(OrderService, instance=True)
    service.checkout.return_value = order
    service.get_order.return_value = order
    service.list_orders.return_value = [order]
    service.list_customer_orders.return_value = [order]
    service.change_status.return_value = order
    return service


@pytest.fixture
def payment_service(payment, method):
    service = create_autospec(PaymentService, instance=True)
    service.list_methods.return_value = [method]
    service.get_payment.return_value = payment
    service.list_order_payments.return_value = [payment]
    service.register_payment.return_value = payment
    service.confirm_payment.return_value = payment
    service.fail_payment.return_value = payment
    service.list_refunds.return_value = []
    return service


@pytest.fixture
def app(user, cart_service, order_service, payment_service):
    application = FastAPI()
    register_exception_handlers(application)
    application.include_router(api_router, prefix="/api/v1")

    application.dependency_overrides.update(
        {
            get_current_user: lambda: user,
            get_cart_service: lambda: cart_service,
            get_order_service: lambda: order_service,
            get_payment_service: lambda: payment_service,
        }
    )

    return application


@pytest.fixture
def client(app):
    with TestClient(app) as instance:
        yield instance


@pytest.fixture
def cart_url(cart, customer):
    return f"/api/v1/customers/{customer.id}/carts/{cart.id}"


def test_create_cart(client, customer, cart_service, user):
    response = client.post(
        "/api/v1/carts",
        json={"customer_id": str(customer.id)},
    )
    assert response.status_code == 200
    cart_service.get_or_create.assert_called_once_with(user.restaurant_id, customer.id)


def test_get_cart(client, cart_url):
    response = client.get(cart_url)
    assert response.status_code == 200


def test_add_item(client, cart_url, product):
    response = client.post(
        f"{cart_url}/items",
        json={
            "product_id": str(product.id),
            "quantity": 2,
        },
    )
    assert response.status_code == 200


@pytest.mark.parametrize("quantity", [0, -1, True, 101])
def test_invalid_quantity(client, cart_url, product, quantity):
    response = client.post(
        f"{cart_url}/items",
        json={
            "product_id": str(product.id),
            "quantity": quantity,
        },
    )
    assert response.status_code == 422


def test_update_quantity(client, cart_url):
    response = client.patch(
        f"{cart_url}/items/{uuid4()}",
        json={"quantity": 3},
    )
    assert response.status_code == 200


def test_remove_item(client, cart_url):
    response = client.delete(f"{cart_url}/items/{uuid4()}")
    assert response.status_code == 200


def test_clear_cart(client, cart_url):
    response = client.delete(f"{cart_url}/items")
    assert response.status_code == 200


def test_cancel_cart(client, cart_url):
    response = client.post(f"{cart_url}/cancel")
    assert response.status_code == 200


def test_checkout(client, cart_url):
    response = client.post(
        f"{cart_url}/checkout",
        json={
            "fulfillment_type": "pickup",
            "expected_total": "30000",
        },
    )
    assert response.status_code == 200
    assert response.json()["total"] == "30000.00"


def test_checkout_rejects_discount(client, cart_url):
    response = client.post(
        f"{cart_url}/checkout",
        json={
            "fulfillment_type": "pickup",
            "expected_total": "30000",
            "discount": "29999",
        },
    )
    assert response.status_code == 422


def test_checkout_delivery_not_configured(client, cart_url, order_service):
    response = client.post(
        f"{cart_url}/checkout",
        json={
            "fulfillment_type": "delivery",
            "expected_total": "30000",
        },
    )
    assert response.status_code == 409
    order_service.checkout.assert_not_called()


def test_cart_permission(client, cart_url, user):
    user.role = UserRole.KITCHEN
    response = client.get(cart_url)
    assert response.status_code == 403


def test_list_orders(client):
    response = client.get("/api/v1/orders")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_order(client, order):
    response = client.get(f"/api/v1/orders/{order.id}")
    assert response.status_code == 200
    assert response.json()["order_number"] == order.order_number


def test_order_history(client, order):
    response = client.get(f"/api/v1/orders/{order.id}/history")
    assert response.status_code == 200


def test_customer_orders(client, customer):
    response = client.get(f"/api/v1/customers/{customer.id}/orders")
    assert response.status_code == 200


def test_order_status(client, order):
    response = client.patch(
        f"/api/v1/orders/{order.id}/status",
        json={"status": "accepted"},
    )
    assert response.status_code == 200


def test_cancel_order(client, order):
    response = client.post(
        f"/api/v1/orders/{order.id}/cancel",
        json={"reason": "Solicitud del cliente"},
    )
    assert response.status_code == 200


def test_payment_methods(client):
    response = client.get("/api/v1/payment-methods")
    assert response.status_code == 200
    assert response.json()[0]["code"] == "cash"


def test_register_payment(client, order, method):
    response = client.post(
        f"/api/v1/orders/{order.id}/payments",
        json={
            "method_id": str(method.id),
            "amount": "30000",
            "idempotency_key": "payment-test-001",
        },
    )
    assert response.status_code == 200


@pytest.mark.parametrize("amount", ["0", "-100"])
def test_invalid_payment(client, order, method, amount):
    response = client.post(
        f"/api/v1/orders/{order.id}/payments",
        json={
            "method_id": str(method.id),
            "amount": amount,
            "idempotency_key": "payment-test-001",
        },
    )
    assert response.status_code == 422


def test_get_payment(client, payment):
    response = client.get(f"/api/v1/payments/{payment.id}")
    assert response.status_code == 200


def test_list_payments(client, order):
    response = client.get(f"/api/v1/orders/{order.id}/payments")
    assert response.status_code == 200


def test_confirm_payment(client, payment, payment_service, user):
    response = client.patch(
        f"/api/v1/payments/{payment.id}/confirm",
        json={"received_amount": "50000"},
    )
    assert response.status_code == 200

    payment_service.confirm_payment.assert_called_once_with(
        user.restaurant_id,
        payment.id,
        user.id,
        received_amount=Money(50000),
        transaction_reference=None,
        receipt_reference=None,
    )


def test_fail_payment(client, payment):
    response = client.patch(
        f"/api/v1/payments/{payment.id}/fail",
        json={"reason": "Pago rechazado"},
    )
    assert response.status_code == 200


def test_list_refunds(client, payment):
    response = client.get(f"/api/v1/payments/{payment.id}/refunds")
    assert response.status_code == 200
    assert response.json() == []


def test_refund_permission(client, payment, user, payment_service):
    user.role = UserRole.CASHIER

    response = client.post(
        f"/api/v1/payments/{payment.id}/refunds",
        json={
            "amount": "10000",
            "reason": "Devolucion",
            "idempotency_key": "refund-test-001",
        },
    )
    assert response.status_code == 403
    payment_service.request_refund.assert_not_called()


def test_refund_operations(client, payment, method, user, payment_service):
    payment.confirm(
        method=method,
        confirmed_by_user_id=user.id,
        received_amount=Money(30000),
    )

    refund = payment.request_refund(
        amount=Money(10000),
        reason="Devolucion",
        authorized_by_user_id=user.id,
        idempotency_key="refund-test-001",
    )

    payment_service.request_refund.return_value = refund
    payment_service.confirm_refund.return_value = refund
    payment_service.cancel_refund.return_value = refund

    base = f"/api/v1/payments/{payment.id}/refunds"

    response = client.post(
        base,
        json={
            "amount": "10000",
            "reason": "Devolucion",
            "idempotency_key": "refund-test-001",
        },
    )
    assert response.status_code == 200

    response = client.patch(
        f"{base}/{refund.id}/confirm",
        json={"transaction_reference": "REF-001"},
    )
    assert response.status_code == 200

    response = client.patch(f"{base}/{refund.id}/cancel")
    assert response.status_code == 200


def test_commercial_openapi(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/api/v1/carts" in paths
    assert "/api/v1/orders" in paths
    assert "/api/v1/payment-methods" in paths
    assert "/api/v1/payments/{payment_id}/refunds" in paths


def test_admin_list_payment_methods(client, user, method, payment_service):
    payment_service.list_admin_methods.return_value = [method]

    response = client.get("/api/v1/payment-methods/admin")

    assert response.status_code == 200
    assert response.json()[0]["code"] == method.code

    payment_service.list_admin_methods.assert_called_once_with(
        user.restaurant_id,
        user.id,
        active_only=False,
    )


def test_admin_list_active_payment_methods(client, user, method, payment_service):
    payment_service.list_admin_methods.return_value = [method]

    response = client.get(
        "/api/v1/payment-methods/admin",
        params={"active_only": True},
    )

    assert response.status_code == 200

    payment_service.list_admin_methods.assert_called_once_with(
        user.restaurant_id,
        user.id,
        active_only=True,
    )


@pytest.mark.parametrize(
    ("code", "name"),
    [("nequi", "Nequi"), ("daviplata", "Daviplata")],
)
def test_admin_create_payment_method(client, user, payment_service, code, name):
    method = PaymentMethod(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        code=code,
        name=name,
        instructions="Numero de prueba",
        requires_reference=True,
        requires_receipt=True,
    )

    payment_service.create_method.return_value = method

    payload = {
        "account_number": None,
        "payment_key": None,
        "qr_reference": None,
        "code": code,
        "name": name,
        "description": None,
        "instructions": "Numero de prueba",
        "requires_reference": True,
        "requires_receipt": True,
    }

    response = client.post(
        "/api/v1/payment-methods",
        json=payload,
    )

    assert response.status_code == 201
    assert response.json()["code"] == code
    assert response.json()["active"] is True

    payment_service.create_method.assert_called_once_with(
        user.restaurant_id,
        user.id,
        **payload,
    )


@pytest.mark.parametrize("code", ["", "invalid code", "a" * 51])
def test_admin_invalid_payment_method_code(client, payment_service, code):
    response = client.post(
        "/api/v1/payment-methods",
        json={"code": code, "name": "Prueba"},
    )

    assert response.status_code == 422
    payment_service.create_method.assert_not_called()


def test_admin_get_payment_method(client, user, method, payment_service):
    payment_service.get_method.return_value = method

    response = client.get(f"/api/v1/payment-methods/{method.id}")

    assert response.status_code == 200
    assert response.json()["id"] == str(method.id)

    payment_service.get_method.assert_called_once_with(
        user.restaurant_id,
        method.id,
        user.id,
    )


def test_admin_update_payment_method(client, user, method, payment_service):
    method.name = "Efectivo actualizado"
    method.instructions = "Pagar al recibir"

    payment_service.update_method.return_value = method

    payload = {
        "account_number": None,
        "payment_key": None,
        "qr_reference": None,
        "name": method.name,
        "description": None,
        "instructions": method.instructions,
        "requires_reference": False,
        "requires_receipt": False,
    }

    response = client.patch(
        f"/api/v1/payment-methods/{method.id}",
        json=payload,
    )

    assert response.status_code == 200
    assert response.json()["instructions"] == "Pagar al recibir"

    payment_service.update_method.assert_called_once_with(
        user.restaurant_id,
        method.id,
        user.id,
        **payload,
    )


@pytest.mark.parametrize(
    ("action", "active"),
    [("activate", True), ("deactivate", False)],
)
def test_admin_change_payment_method_status(
    client, user, method, payment_service, action, active
):
    method.active = active
    payment_service.set_method_active.return_value = method

    response = client.patch(f"/api/v1/payment-methods/{method.id}/{action}")

    assert response.status_code == 200
    assert response.json()["active"] is active

    payment_service.set_method_active.assert_called_once_with(
        user.restaurant_id,
        method.id,
        user.id,
        active=active,
    )


def test_admin_payment_methods_permission_denied(client, user, payment_service):
    user.role = UserRole.KITCHEN

    response = client.get("/api/v1/payment-methods/admin")

    assert response.status_code == 403
    payment_service.list_admin_methods.assert_not_called()


def test_admin_create_payment_method_permission_denied(client, user, payment_service):
    user.role = UserRole.KITCHEN

    response = client.post(
        "/api/v1/payment-methods",
        json={"code": "nequi", "name": "Nequi"},
    )

    assert response.status_code == 403
    payment_service.create_method.assert_not_called()


def test_operational_payment_methods_contract(client, user, method, payment_service):
    response = client.get("/api/v1/payment-methods")

    assert response.status_code == 200
    assert response.json()[0]["code"] == method.code

    payment_service.list_methods.assert_called_once_with(user.restaurant_id)
    payment_service.list_admin_methods.assert_not_called()
