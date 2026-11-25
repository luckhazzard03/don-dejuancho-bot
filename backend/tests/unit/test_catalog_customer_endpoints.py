from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.service_dependencies import (
    get_catalog_service,
    get_customer_service,
    get_modifier_service,
)
from app.api.staff_dependencies import get_current_user
from app.api.v1.router import api_router
from app.core.exceptions import register_exception_handlers
from app.domain.entities.category import Category
from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.entities.modifier import ModifierGroup
from app.domain.entities.product import Product
from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.value_objects import Address, Money, PhoneNumber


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
def category(user):
    return Category(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        name="Hamburguesas",
    )


@pytest.fixture
def product(user, category):
    return Product(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        category_id=category.id,
        name="Hamburguesa especial",
        price=Money(15000),
        price_verified=True,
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
def catalog(category, product):
    service = MagicMock()
    service.list_categories.return_value = [category]
    service.create_category.return_value = category
    service.list_products.return_value = [product]
    service.search_products.return_value = [product]
    service.get_product.return_value = product
    service.create_product.return_value = product
    service.change_product_price.return_value = product
    service.verify_product_price.return_value = product
    service.set_product_availability.return_value = product
    return service


@pytest.fixture
def modifiers(user):
    service = MagicMock()
    service.list_options.return_value = []
    service.create_group.return_value = ModifierGroup(
        id=uuid4(),
        restaurant_id=user.restaurant_id,
        name="Adiciones",
    )
    return service


@pytest.fixture
def customers(customer):
    service = MagicMock()
    service.get_or_create.return_value = customer
    service.get_customer.return_value = customer
    service.get_by_phone.return_value = customer
    service.update_name.return_value = customer
    service.update_email.return_value = customer
    service.list_addresses.return_value = []
    service.get_default_address.return_value = None
    service.add_address.return_value = CustomerAddress(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        customer_id=customer.id,
        address=Address(
            address="Calle 10 # 20-30",
            neighborhood="Centro",
        ),
    )
    return service


@pytest.fixture
def app(user, catalog, modifiers, customers):
    application = FastAPI()
    register_exception_handlers(application)
    application.include_router(api_router, prefix="/api/v1")
    application.dependency_overrides[get_current_user] = lambda: user
    application.dependency_overrides[get_catalog_service] = lambda: catalog
    application.dependency_overrides[get_modifier_service] = lambda: modifiers
    application.dependency_overrides[get_customer_service] = lambda: customers
    return application


@pytest.fixture
def client(app):
    with TestClient(app) as instance:
        yield instance


def test_categories(client, catalog, user):
    response = client.get("/api/v1/categories")
    assert response.status_code == 200
    assert response.json()[0]["name"] == "Hamburguesas"
    catalog.list_categories.assert_called_once_with(
        user.restaurant_id, limit=100, offset=0
    )


def test_create_category(client):
    response = client.post(
        "/api/v1/categories",
        json={"name": "Hamburguesas"},
    )
    assert response.status_code == 201


def test_category_products(client, category):
    response = client.get(f"/api/v1/categories/{category.id}/products")
    assert response.status_code == 200
    assert response.json()[0]["price"] == "15000.00"


def test_search_products(client):
    response = client.get("/api/v1/products", params={"q": "hamburguesa"})
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_get_product(client, product):
    response = client.get(f"/api/v1/products/{product.id}")
    assert response.status_code == 200
    assert response.json()["id"] == str(product.id)


def test_create_product(client, category):
    response = client.post(
        "/api/v1/products",
        json={
            "category_id": str(category.id),
            "name": "Hamburguesa especial",
            "price": "15000",
        },
    )
    assert response.status_code == 201


def test_reject_negative_price(client, category):
    response = client.post(
        "/api/v1/products",
        json={
            "category_id": str(category.id),
            "name": "Hamburguesa",
            "price": "-100",
        },
    )
    assert response.status_code == 422


def test_reject_restaurant_override(client):
    response = client.post(
        "/api/v1/categories",
        json={
            "name": "Hamburguesas",
            "restaurant_id": str(uuid4()),
        },
    )
    assert response.status_code == 422


def test_create_product_permission(client, user, category, catalog):
    user.role = UserRole.KITCHEN
    response = client.post(
        "/api/v1/products",
        json={
            "category_id": str(category.id),
            "name": "Hamburguesa",
            "price": "15000",
        },
    )
    assert response.status_code == 403
    catalog.create_product.assert_not_called()


def test_update_price(client, product, catalog, user):
    response = client.patch(
        f"/api/v1/products/{product.id}/price",
        json={"price": "18000"},
    )
    assert response.status_code == 200
    catalog.change_product_price.assert_called_once_with(
        user.restaurant_id, product.id, Money(18000)
    )


def test_verify_price(client, product):
    response = client.post(f"/api/v1/products/{product.id}/verify-price")
    assert response.status_code == 200


def test_update_availability(client, product):
    response = client.patch(
        f"/api/v1/products/{product.id}/availability",
        json={"available": False},
    )
    assert response.status_code == 200


def test_modifier_options(client, product):
    response = client.get(f"/api/v1/products/{product.id}/modifiers")
    assert response.status_code == 200
    assert response.json() == []


def test_create_modifier_group(client):
    response = client.post(
        "/api/v1/modifier-groups",
        json={"name": "Adiciones"},
    )
    assert response.status_code == 201


def test_assign_modifier_group(client, product):
    response = client.put(f"/api/v1/products/{product.id}/modifier-groups/{uuid4()}")
    assert response.status_code == 204


def test_create_customer(client, customer):
    response = client.post(
        "/api/v1/customers",
        json={"phone": "3001234567"},
    )
    assert response.status_code == 200
    assert response.json()["id"] == str(customer.id)


def test_get_customer(client, customer):
    response = client.get(f"/api/v1/customers/{customer.id}")
    assert response.status_code == 200


def test_customer_by_phone(client):
    response = client.get(
        "/api/v1/customers/by-phone",
        params={"phone": "3001234567"},
    )
    assert response.status_code == 200


def test_update_customer_name(client, customer):
    response = client.patch(
        f"/api/v1/customers/{customer.id}/name",
        json={"full_name": "Cliente actualizado"},
    )
    assert response.status_code == 200


def test_update_customer_email(client, customer):
    response = client.patch(
        f"/api/v1/customers/{customer.id}/email",
        json={"email": "cliente@example.com"},
    )
    assert response.status_code == 200


def test_customer_addresses(client, customer):
    response = client.get(f"/api/v1/customers/{customer.id}/addresses")
    assert response.status_code == 200
    assert response.json() == []


def test_customer_default_address(client, customer):
    response = client.get(f"/api/v1/customers/{customer.id}/addresses/default")
    assert response.status_code == 200
    assert response.json() is None


def test_add_address(client, customer):
    response = client.post(
        f"/api/v1/customers/{customer.id}/addresses",
        json={
            "address": {
                "address": "Calle 10 # 20-30",
                "neighborhood": "Centro",
            }
        },
    )
    assert response.status_code == 201


def test_set_default_address(client, customer):
    response = client.put(
        f"/api/v1/customers/{customer.id}/addresses/{uuid4()}/default"
    )
    assert response.status_code == 204


def test_deactivate_address(client, customer):
    response = client.delete(f"/api/v1/customers/{customer.id}/addresses/{uuid4()}")
    assert response.status_code == 204


def test_invalid_pagination(client):
    response = client.get("/api/v1/categories", params={"limit": 0})
    assert response.status_code == 422


def test_openapi_catalog(client):
    response = client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/categories" in paths
    assert "/api/v1/products" in paths
    assert "/api/v1/customers" in paths
    assert "/api/v1/modifier-groups" in paths
