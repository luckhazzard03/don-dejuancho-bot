from uuid import uuid4

import pytest

from app.domain.entities.tenant import Tenant
from app.domain.exceptions import ConflictError, ValidationError
from app.mappers.tenant_mapper import TenantMapper


def make_tenant(**kwargs):
    values = {
        "id": uuid4(),
        "name": "Don Dejuancho",
        "slug": "don-dejuancho",
    }
    values.update(kwargs)
    return Tenant(**values)


def test_tenant_normalizes_values():
    tenant = make_tenant(
        name=" Don Dejuancho ",
        slug=" DON-DEJUANCHO ",
    )

    assert tenant.name == "Don Dejuancho"
    assert tenant.slug == "don-dejuancho"


@pytest.mark.parametrize("name", ["", " ", "a" * 151])
def test_tenant_rejects_invalid_name(name):
    with pytest.raises(ValidationError):
        make_tenant(name=name)


@pytest.mark.parametrize("slug", ["", " ", "a" * 101])
def test_tenant_rejects_invalid_slug(slug):
    with pytest.raises(ValidationError):
        make_tenant(slug=slug)


def test_tenant_activation():
    tenant = make_tenant()

    tenant.deactivate()
    assert not tenant.can_operate()

    tenant.activate()
    assert tenant.can_operate()


def test_inactive_tenant_cannot_operate():
    tenant = make_tenant(active=False)

    with pytest.raises(ConflictError):
        tenant.ensure_active()


def test_tenant_mapper_roundtrip():
    tenant = make_tenant(
        nit="123456789",
        email="admin@example.com",
        phone="3001234567",
    )

    mapper = TenantMapper()
    model = mapper.to_model(tenant)
    restored = mapper.to_domain(model)

    assert restored == tenant


def test_tenant_mapper_rejects_different_id():
    mapper = TenantMapper()
    model = mapper.to_model(make_tenant())

    with pytest.raises(ValidationError):
        mapper.update_model(make_tenant(), model)
