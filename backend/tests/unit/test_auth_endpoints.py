from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.dependencies import get_unit_of_work
from app.api.security_dependencies import get_token_claims
from app.api.service_dependencies import get_auth_service
from app.api.staff_dependencies import (
    RequireStaffPermissions,
    get_current_user,
)
from app.api.v1.endpoints.auth import router
from app.core.authentication.token_manager import TokenClaims
from app.core.exceptions import register_exception_handlers
from app.core.permissions import PermissionPolicy
from app.domain.entities.user import User
from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
)
from app.schemas.auth import LoginRequest
from app.services.auth_service import AuthResult


@pytest.fixture
def user():
    return User(
        id=uuid4(),
        restaurant_id=uuid4(),
        role=UserRole.OWNER,
        full_name="Administrador",
        email="admin@example.com",
        password_hash="private-hash",
    )


@pytest.fixture
def claims(user):
    now = datetime.now(UTC)

    return TokenClaims(
        user_id=user.id,
        restaurant_id=user.restaurant_id,
        role=user.role,
        token_id=uuid4(),
        issued_at=now,
        expires_at=now + timedelta(minutes=30),
    )


@pytest.fixture
def uow(user):
    instance = MagicMock()
    instance.__enter__.return_value = instance
    instance.__exit__.return_value = None
    instance.restaurants.get_by_id.return_value.active = True
    instance.users.get_by_id.return_value = user

    return instance


@pytest.fixture
def service(user):
    instance = MagicMock()

    instance.login.return_value = AuthResult(
        access_token="test-token",
        expires_in=1800,
        user_id=user.id,
        restaurant_id=user.restaurant_id,
        full_name=user.full_name,
        role=user.role,
    )

    return instance


@pytest.fixture
def app(service, claims, uow):
    application = FastAPI()
    register_exception_handlers(application)
    application.include_router(
        router,
        prefix="/api/v1",
    )

    application.dependency_overrides[get_auth_service] = lambda: service

    application.dependency_overrides[get_token_claims] = lambda: claims

    application.dependency_overrides[get_unit_of_work] = lambda: uow

    return application


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def test_login_success(client, service, user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "restaurant_id": str(user.restaurant_id),
            "email": user.email,
            "password": "secure-password",
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == "test-token"
    assert response.json()["token_type"] == "bearer"
    assert response.headers["cache-control"] == "no-store"

    service.login.assert_called_once_with(
        restaurant_id=user.restaurant_id,
        email=user.email,
        password="secure-password",
    )


def test_login_invalid_credentials(client, service, user):
    service.login.side_effect = AuthenticationError("Credenciales invalidas.")

    response = client.post(
        "/api/v1/auth/login",
        json={
            "restaurant_id": str(user.restaurant_id),
            "email": user.email,
            "password": "incorrect-password",
        },
    )

    assert response.status_code == 401


def test_login_invalid_email(client, user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "restaurant_id": str(user.restaurant_id),
            "email": "invalid-email",
            "password": "secure-password",
        },
    )

    assert response.status_code == 422


def test_login_rejects_extra_fields(client, user):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "restaurant_id": str(user.restaurant_id),
            "email": user.email,
            "password": "secure-password",
            "role": "superadmin",
        },
    )

    assert response.status_code == 422


def test_password_is_masked(user):
    request = LoginRequest(
        restaurant_id=user.restaurant_id,
        email=user.email,
        password="secure-password",
    )

    assert "secure-password" not in repr(request)


def test_password_max_length(user):
    with pytest.raises(ValidationError):
        LoginRequest(
            restaurant_id=user.restaurant_id,
            email=user.email,
            password="a" * 129,
        )


def test_current_user(client, user):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(user.id)
    assert data["role"] == user.role.value
    assert data["active"] is True
    assert "password_hash" not in data
    assert "private-hash" not in response.text
    assert Permission.PRODUCT_CREATE.value in data["permissions"]


def test_current_user_inactive(client, user):
    user.active = False

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_current_user_role_changed(client, user):
    user.role = UserRole.KITCHEN

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_current_user_missing(client, uow):
    uow.users.get_by_id.return_value = None

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_restaurant_inactive(client, uow):
    uow.restaurants.get_by_id.return_value.active = False

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_foreign_restaurant(client, user):
    user.restaurant_id = uuid4()

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_missing_token(client, app):
    app.dependency_overrides.pop(get_token_claims)

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_live_identity(claims, uow, user):
    assert get_current_user(claims, uow) is user


def test_staff_permission_allowed(user):
    dependency = RequireStaffPermissions(Permission.PRODUCT_CREATE)

    assert (
        dependency(
            user,
            PermissionPolicy(),
        )
        is user
    )


def test_staff_permission_denied(user):
    user.role = UserRole.KITCHEN

    dependency = RequireStaffPermissions(Permission.PRODUCT_CREATE)

    with pytest.raises(AuthorizationError):
        dependency(user, PermissionPolicy())


def test_staff_any_permission(user):
    user.role = UserRole.KITCHEN

    dependency = RequireStaffPermissions(
        Permission.PRODUCT_CREATE,
        Permission.PRODUCT_READ,
        require_all=False,
    )

    assert (
        dependency(
            user,
            PermissionPolicy(),
        )
        is user
    )


def test_staff_empty_permissions():
    with pytest.raises(ValueError):
        RequireStaffPermissions()


def test_openapi_authentication(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200

    schema = response.json()

    assert "/api/v1/auth/login" in schema["paths"]
    assert "/api/v1/auth/me" in schema["paths"]
    assert "StaffBearer" in (schema["components"]["securitySchemes"])
