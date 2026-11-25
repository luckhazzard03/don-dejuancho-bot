import pytest

from app.domain.exceptions import (
    AuthenticationError,
    AuthorizationError,
    BusinessError,
    ConflictError,
    DuplicateResourceError,
    InvalidStateTransitionError,
    NotFoundError,
    ValidationError,
)


def test_business_error():
    error = BusinessError("Error de prueba")

    assert error.code == "BUSINESS_ERROR"
    assert error.message == "Error de prueba"


def test_not_found():
    error = NotFoundError("Producto", "123")

    assert error.code == "RESOURCE_NOT_FOUND"
    assert error.details["identifier"] == "123"


def test_validation_error():
    error = ValidationError(
        "Cantidad invalida.",
        field="quantity",
    )

    assert error.details["field"] == "quantity"


def test_authentication_error():
    assert AuthenticationError().code == "AUTHENTICATION_ERROR"


def test_authorization_error():
    assert AuthorizationError().code == "AUTHORIZATION_ERROR"


def test_conflict_error():
    error = ConflictError("Conflicto de prueba.")

    assert isinstance(error, BusinessError)


def test_invalid_transition():
    error = InvalidStateTransitionError(
        "preparing",
        "cancelled",
    )

    assert error.code == "INVALID_STATE_TRANSITION"
    assert error.details["current_state"] == "preparing"


def test_duplicate_resource():
    error = DuplicateResourceError("Pedido")

    assert error.code == "DUPLICATE_RESOURCE"


def test_exception_inheritance():
    with pytest.raises(BusinessError):
        raise ValidationError("Error de prueba.")
