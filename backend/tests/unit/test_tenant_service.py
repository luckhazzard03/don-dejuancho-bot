from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.domain.entities.restaurant import Restaurant
from app.domain.entities.tenant import Tenant
from app.domain.exceptions import ConflictError, NotFoundError
from app.services.tenant_service import TenantService


@pytest.fixture
def uow():
    mock = MagicMock()
    mock.__enter__.return_value = mock
    mock.__exit__.return_value = False

    mock.tenants.get_by_id.return_value = None
    mock.tenants.get_by_slug.return_value = None
    mock.tenants.create.side_effect = lambda entity: entity

    mock.restaurants.get_by_id.return_value = None
    mock.restaurants.get_by_slug.return_value = None
    mock.restaurants.create.side_effect = lambda entity: entity

    return mock


@pytest.fixture
def tenant():
    return Tenant(
        id=uuid4(),
        name="Don Dejuancho",
        slug="don-dejuancho",
    )


def test_create_tenant(uow):
    service = TenantService(uow)

    result = service.create_tenant(
        "Nuevo comercio",
        "nuevo-comercio",
    )

    assert result.name == "Nuevo comercio"
    assert result.active

    uow.tenants.create.assert_called_once()
    uow.commit.assert_called_once()


def test_duplicate_tenant(uow, tenant):
    uow.tenants.get_by_slug.return_value = tenant

    with pytest.raises(ConflictError):
        TenantService(uow).create_tenant(
            tenant.name,
            tenant.slug,
        )

    uow.commit.assert_not_called()


def test_get_tenant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    result = TenantService(uow).get_tenant(tenant.id)

    assert result == tenant


def test_tenant_not_found(uow):
    with pytest.raises(NotFoundError):
        TenantService(uow).get_tenant(uuid4())


def test_list_tenants(uow, tenant):
    uow.tenants.list_all.return_value = [tenant]
    uow.tenants.count.return_value = 1

    result, total = TenantService(uow).list_tenants()

    assert result == [tenant]
    assert total == 1


def test_update_tenant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    result = TenantService(uow).update_tenant(
        tenant.id,
        name="Nombre actualizado",
        nit="123456789",
        email="admin@example.com",
        phone="3001234567",
    )

    assert result.name == "Nombre actualizado"
    assert result.slug == tenant.slug
    assert result.id == tenant.id

    uow.commit.assert_called_once()


def test_suspend_tenant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    result = TenantService(uow).suspend_tenant(tenant.id)

    assert not result.active
    uow.commit.assert_called_once()


def test_activate_tenant(uow, tenant):
    tenant.deactivate()
    uow.tenants.get_by_id.return_value = tenant

    result = TenantService(uow).activate_tenant(tenant.id)

    assert result.active
    uow.commit.assert_called_once()


def test_create_restaurant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    result = TenantService(uow).create_restaurant(
        tenant.id,
        "Sucursal Norte",
        "sucursal-norte",
    )

    assert result.tenant_id == tenant.id
    assert result.active

    uow.commit.assert_called_once()


def test_inactive_tenant_cannot_create_restaurant(uow, tenant):
    tenant.deactivate()
    uow.tenants.get_by_id.return_value = tenant

    with pytest.raises(ConflictError):
        TenantService(uow).create_restaurant(
            tenant.id,
            "Sucursal Norte",
            "sucursal-norte",
        )

    uow.restaurants.create.assert_not_called()
    uow.commit.assert_not_called()


def test_duplicate_restaurant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    uow.restaurants.get_by_slug.return_value = Restaurant(
        id=uuid4(),
        name="Sucursal existente",
        slug="sucursal-norte",
        tenant_id=tenant.id,
    )

    with pytest.raises(ConflictError):
        TenantService(uow).create_restaurant(
            tenant.id,
            "Sucursal Norte",
            "sucursal-norte",
        )

    uow.commit.assert_not_called()


def test_list_restaurants_by_tenant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant
    uow.restaurants.list_by_tenant.return_value = []

    result = TenantService(uow).list_restaurants(
        tenant.id,
    )

    assert result == []

    uow.restaurants.list_by_tenant.assert_called_once_with(
        tenant.id,
        active_only=False,
        offset=0,
        limit=50,
    )


def test_cannot_modify_restaurant_from_other_tenant(
    uow,
    tenant,
):
    uow.tenants.get_by_id.return_value = tenant

    restaurant = Restaurant(
        id=uuid4(),
        name="Otro restaurante",
        slug="otro-restaurante",
        tenant_id=uuid4(),
    )

    uow.restaurants.get_by_id.return_value = restaurant

    with pytest.raises(NotFoundError):
        TenantService(uow).set_restaurant_active(
            tenant.id,
            restaurant.id,
            False,
        )

    uow.restaurants.update.assert_not_called()
    uow.commit.assert_not_called()


def test_deactivate_restaurant(uow, tenant):
    uow.tenants.get_by_id.return_value = tenant

    restaurant = Restaurant(
        id=uuid4(),
        name="Sucursal Norte",
        slug="sucursal-norte",
        tenant_id=tenant.id,
    )

    uow.restaurants.get_by_id.return_value = restaurant

    result = TenantService(uow).set_restaurant_active(
        tenant.id,
        restaurant.id,
        False,
    )

    assert not result.active
    uow.commit.assert_called_once()
