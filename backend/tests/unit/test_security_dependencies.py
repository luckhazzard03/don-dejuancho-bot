from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.api.security_dependencies import (
    InternalAuthDep,
    RequirePermissions,
    TokenClaimsDep,
)
from app.core.authentication import (
    InternalAuthenticator,
    TokenManager,
)
from app.core.exceptions import register_exception_handlers
from app.core.security import (
    get_internal_authenticator,
    get_token_manager,
)
from app.domain.enums.permission import Permission
from app.domain.enums.user_role import UserRole

TEST_SECRET = "jwt-unit-test-secret-" + "a" * 48
INTERNAL_TOKEN = "internal-unit-test-token-" + "b" * 48


@pytest.fixture
def manager():
    return TokenManager(TEST_SECRET)


@pytest.fixture
def client(manager):
    app = FastAPI()

    register_exception_handlers(app)

    app.dependency_overrides[get_token_manager] = lambda: manager

    app.dependency_overrides[get_internal_authenticator] = lambda: (
        InternalAuthenticator(INTERNAL_TOKEN)
    )

    @app.get("/public")
    def public_endpoint():
        return {"status": "ok"}

    @app.get("/identity")
    def identity_endpoint(claims: TokenClaimsDep):
        return {
            "user_id": str(claims.user_id),
            "role": claims.role.value,
        }

    @app.post(
        "/payments/confirm",
        dependencies=[Depends(RequirePermissions(Permission.PAYMENT_CONFIRM))],
    )
    def confirm_payment():
        return {"status": "authorized"}

    @app.post(
        "/orders/prepare",
        dependencies=[Depends(RequirePermissions(Permission.ORDER_PREPARE))],
    )
    def prepare_order():
        return {"status": "authorized"}

    @app.post(
        "/all-permissions",
        dependencies=[
            Depends(
                RequirePermissions(
                    Permission.ORDER_CREATE,
                    Permission.PAYMENT_CONFIRM,
                )
            )
        ],
    )
    def all_permissions():
        return {"status": "authorized"}

    @app.post(
        "/any-permission",
        dependencies=[
            Depends(
                RequirePermissions(
                    Permission.ORDER_PREPARE,
                    Permission.ORDER_DISPATCH,
                    require_all=False,
                )
            )
        ],
    )
    def any_permission():
        return {"status": "authorized"}

    @app.post("/internal")
    def internal_endpoint(auth: InternalAuthDep):
        return {"status": "authorized"}

    with TestClient(app) as test_client:
        yield test_client


def authorization_headers(manager, role):
    token = manager.create_access_token(
        user_id=uuid4(),
        restaurant_id=uuid4(),
        role=role,
    )

    return {"Authorization": f"Bearer {token}"}


def test_public_endpoint(client):
    assert client.get("/public").status_code == 200


def test_identity_missing_token(client):
    response = client.get("/identity")

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_identity_invalid_token(client):
    response = client.get(
        "/identity",
        headers={"Authorization": "Bearer invalid"},
    )

    assert response.status_code == 401


def test_identity_invalid_scheme(client):
    response = client.get(
        "/identity",
        headers={"Authorization": "Basic invalid"},
    )

    assert response.status_code == 401


def test_identity_empty_bearer(client):
    response = client.get(
        "/identity",
        headers={"Authorization": "Bearer"},
    )

    assert response.status_code == 401


@pytest.mark.parametrize("role", list(UserRole))
def test_identity_valid_token(client, manager, role):
    response = client.get(
        "/identity",
        headers=authorization_headers(manager, role),
    )

    assert response.status_code == 200
    assert response.json()["role"] == role.value


def test_identity_wrong_signature(client):
    foreign_manager = TokenManager("foreign-secret-" + "x" * 48)

    response = client.get(
        "/identity",
        headers=authorization_headers(
            foreign_manager,
            UserRole.OWNER,
        ),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        UserRole.SUPERADMIN,
        UserRole.OWNER,
        UserRole.ADMIN,
        UserRole.CASHIER,
    ],
)
def test_payment_confirmation_allowed(
    client,
    manager,
    role,
):
    response = client.post(
        "/payments/confirm",
        headers=authorization_headers(manager, role),
    )

    assert response.status_code == 200


@pytest.mark.parametrize(
    "role",
    [UserRole.KITCHEN, UserRole.DISPATCHER],
)
def test_payment_confirmation_denied(
    client,
    manager,
    role,
):
    response = client.post(
        "/payments/confirm",
        headers=authorization_headers(manager, role),
    )

    assert response.status_code == 403


def test_kitchen_can_prepare_order(client, manager):
    response = client.post(
        "/orders/prepare",
        headers=authorization_headers(
            manager,
            UserRole.KITCHEN,
        ),
    )

    assert response.status_code == 200


def test_cashier_cannot_prepare_order(client, manager):
    response = client.post(
        "/orders/prepare",
        headers=authorization_headers(
            manager,
            UserRole.CASHIER,
        ),
    )

    assert response.status_code == 403


def test_all_permissions_allowed(client, manager):
    response = client.post(
        "/all-permissions",
        headers=authorization_headers(
            manager,
            UserRole.CASHIER,
        ),
    )

    assert response.status_code == 200


def test_all_permissions_denied(client, manager):
    response = client.post(
        "/all-permissions",
        headers=authorization_headers(
            manager,
            UserRole.KITCHEN,
        ),
    )

    assert response.status_code == 403


@pytest.mark.parametrize(
    "role",
    [UserRole.KITCHEN, UserRole.DISPATCHER],
)
def test_any_permission_allowed(client, manager, role):
    response = client.post(
        "/any-permission",
        headers=authorization_headers(manager, role),
    )

    assert response.status_code == 200


def test_any_permission_denied(client, manager):
    response = client.post(
        "/any-permission",
        headers=authorization_headers(
            manager,
            UserRole.CASHIER,
        ),
    )

    assert response.status_code == 403


def test_internal_valid_token(client):
    response = client.post(
        "/internal",
        headers={"X-Internal-Token": INTERNAL_TOKEN},
    )

    assert response.status_code == 200


def test_internal_missing_token(client):
    response = client.post("/internal")

    assert response.status_code == 401


def test_internal_wrong_token(client):
    response = client.post(
        "/internal",
        headers={"X-Internal-Token": "x" * 48},
    )

    assert response.status_code == 401


def test_internal_rejects_staff_jwt(client, manager):
    response = client.post(
        "/internal",
        headers=authorization_headers(
            manager,
            UserRole.SUPERADMIN,
        ),
    )

    assert response.status_code == 401


def test_staff_endpoint_rejects_internal_token(client):
    response = client.get(
        "/identity",
        headers={"X-Internal-Token": INTERNAL_TOKEN},
    )

    assert response.status_code == 401


def test_duplicate_authorization_headers(client, manager):
    headers = authorization_headers(
        manager,
        UserRole.OWNER,
    )

    response = client.get(
        "/identity",
        headers=[
            ("Authorization", headers["Authorization"]),
            ("Authorization", headers["Authorization"]),
        ],
    )

    assert response.status_code == 401


def test_duplicate_internal_headers(client):
    response = client.post(
        "/internal",
        headers=[
            ("X-Internal-Token", INTERNAL_TOKEN),
            ("X-Internal-Token", INTERNAL_TOKEN),
        ],
    )

    assert response.status_code == 401


def test_empty_permission_configuration():
    with pytest.raises(ValueError):
        RequirePermissions()


def test_invalid_permission_configuration():
    with pytest.raises(ValueError):
        RequirePermissions("payment:confirm")


def test_invalid_permission_mode():
    with pytest.raises(TypeError):
        RequirePermissions(
            Permission.ORDER_READ,
            require_all="invalid",
        )


def test_authentication_error_hides_token(client):
    invalid_token = "private-invalid-token"

    response = client.get(
        "/identity",
        headers={"Authorization": f"Bearer {invalid_token}"},
    )

    assert response.status_code == 401
    assert invalid_token not in response.text


def test_authorization_error_structure(client, manager):
    response = client.post(
        "/payments/confirm",
        headers=authorization_headers(
            manager,
            UserRole.KITCHEN,
        ),
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "AUTHORIZATION_ERROR"
    assert response.json()["error"]["details"] == {}


def test_security_schemes_in_openapi(client):
    response = client.get("/openapi.json")

    schemes = response.json()["components"]["securitySchemes"]

    assert schemes["StaffBearer"]["type"] == "oauth2"
    assert (
        schemes["StaffBearer"]["flows"]["password"]["tokenUrl"] == "api/v1/auth/token"
    )
    assert schemes["InternalServiceToken"]["name"] == "X-Internal-Token"
