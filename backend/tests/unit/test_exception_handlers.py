import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    BusinessExceptionHandler,
    register_exception_handlers,
)
from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessError,
    ConflictError,
    NotFoundError,
    ValidationError,
)


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (AuthenticationError(), 401),
        (AuthorizationError(), 403),
        (NotFoundError("Producto", "123"), 404),
        (ConflictError("Conflicto de negocio"), 409),
        (ValidationError("Dato invalido"), 422),
        (BusinessError("Error de negocio"), 400),
    ],
)
def test_exception_status_mapping(
    exception,
    expected_status,
):
    assert BusinessExceptionHandler.resolve_status_code(exception) == expected_status


@pytest.mark.parametrize(
    ("exception", "expected_status"),
    [
        (AuthenticationError(), 401),
        (AuthorizationError(), 403),
        (NotFoundError("Producto", "123"), 404),
        (ConflictError("Conflicto de negocio"), 409),
        (ValidationError("Dato invalido"), 422),
        (BusinessError("Error de negocio"), 400),
    ],
)
def test_exception_http_response(
    exception,
    expected_status,
):
    app = FastAPI()

    register_exception_handlers(app)

    @app.get("/error")
    def raise_error():
        raise exception

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == exception.code
    assert response.headers["Cache-Control"] == "no-store"


def test_authentication_message_is_generic():
    app = FastAPI()

    register_exception_handlers(app)

    @app.get("/error")
    def raise_error():
        raise AuthenticationError("Informacion privada")

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == 401
    assert "Informacion privada" not in response.text
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_validation_details_preserved():
    app = FastAPI()

    register_exception_handlers(app)

    @app.get("/error")
    def raise_error():
        raise ValidationError(
            "Cantidad invalida",
            field="quantity",
        )

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == 422
    assert response.json()["error"]["details"]["field"] == "quantity"


def test_unexpected_exception_not_exposed():
    app = FastAPI()

    register_exception_handlers(app)

    @app.get("/error")
    def raise_error():
        raise RuntimeError("Informacion interna privada")

    with TestClient(
        app,
        raise_server_exceptions=False,
    ) as client:
        response = client.get("/error")

    assert response.status_code == 500
    assert "Informacion interna privada" not in response.text


def test_production_application_handler_registered():
    from app.main import app

    assert BusinessError in app.exception_handlers
