from dataclasses import FrozenInstanceError
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from app.core.authentication import TokenManager
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import (
    AuthenticationError,
    ValidationError,
)

TEST_SECRET = "test-secret-key-only-for-unit-tests-123456789"


@pytest.fixture
def manager():
    return TokenManager(
        secret_key=TEST_SECRET,
        expire_minutes=30,
    )


@pytest.fixture
def user_id():
    return uuid4()


@pytest.fixture
def restaurant_id():
    return uuid4()


@pytest.fixture
def token(manager, user_id, restaurant_id):
    return manager.create_access_token(
        user_id=user_id,
        restaurant_id=restaurant_id,
        role=UserRole.OWNER,
    )


@pytest.fixture
def payload(token):
    return jwt.decode(
        token,
        options={"verify_signature": False},
    )


def sign_payload(payload, secret=TEST_SECRET, algorithm="HS256"):
    return jwt.encode(
        payload,
        secret,
        algorithm=algorithm,
    )


def test_token_manager_creation(manager):
    assert manager.expires_in_seconds == 1800


def test_token_manager_short_secret():
    with pytest.raises(ValidationError):
        TokenManager("short-secret")


def test_token_manager_empty_secret():
    with pytest.raises(ValidationError):
        TokenManager("")


def test_token_manager_invalid_algorithm():
    with pytest.raises(ValidationError):
        TokenManager(TEST_SECRET, algorithm="none")


def test_token_manager_invalid_expiration():
    with pytest.raises(ValidationError):
        TokenManager(TEST_SECRET, expire_minutes=0)


def test_token_manager_boolean_expiration():
    with pytest.raises(ValidationError):
        TokenManager(TEST_SECRET, expire_minutes=True)


def test_token_manager_excessive_expiration():
    with pytest.raises(ValidationError):
        TokenManager(TEST_SECRET, expire_minutes=1441)


def test_token_creation(token):
    assert isinstance(token, str)
    assert len(token.split(".")) == 3


def test_token_valid_decoding(
    manager,
    token,
    user_id,
    restaurant_id,
):
    claims = manager.decode_access_token(token)

    assert claims.user_id == user_id
    assert claims.restaurant_id == restaurant_id
    assert claims.role == UserRole.OWNER
    assert claims.token_type == "access"


def test_token_expiration_duration(manager, token):
    claims = manager.decode_access_token(token)

    assert (claims.expires_at - claims.issued_at).total_seconds() == 1800


def test_token_timezone(manager, token):
    claims = manager.decode_access_token(token)

    assert claims.issued_at.tzinfo == UTC
    assert claims.expires_at.tzinfo == UTC


def test_token_unique_identifier(
    manager,
    user_id,
    restaurant_id,
):
    first = manager.create_access_token(
        user_id,
        restaurant_id,
        UserRole.OWNER,
    )

    second = manager.create_access_token(
        user_id,
        restaurant_id,
        UserRole.OWNER,
    )

    first_claims = manager.decode_access_token(first)
    second_claims = manager.decode_access_token(second)

    assert first_claims.token_id != second_claims.token_id


def test_token_claims_immutable(manager, token):
    claims = manager.decode_access_token(token)

    with pytest.raises(FrozenInstanceError):
        claims.role = UserRole.ADMIN


def test_token_invalid_user_id(manager, restaurant_id):
    with pytest.raises(ValidationError):
        manager.create_access_token(
            "invalid",
            restaurant_id,
            UserRole.OWNER,
        )


def test_token_invalid_restaurant_id(manager, user_id):
    with pytest.raises(ValidationError):
        manager.create_access_token(
            user_id,
            "invalid",
            UserRole.OWNER,
        )


def test_token_invalid_role(manager, user_id, restaurant_id):
    with pytest.raises(ValidationError):
        manager.create_access_token(
            user_id,
            restaurant_id,
            "invalid-role",
        )


def test_token_empty(manager):
    with pytest.raises(AuthenticationError):
        manager.decode_access_token("")


def test_token_invalid_format(manager):
    with pytest.raises(AuthenticationError):
        manager.decode_access_token("invalid-token")


def test_token_invalid_type(manager):
    with pytest.raises(AuthenticationError):
        manager.decode_access_token(None)


def test_token_oversized(manager):
    with pytest.raises(AuthenticationError):
        manager.decode_access_token("a" * 4097)


def test_token_wrong_signature(manager, payload):
    forged = sign_payload(
        payload,
        secret="different-secret-for-testing-1234567890",
    )

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(forged)


def test_token_expired(manager, payload):
    now = datetime.now(UTC)

    payload["iat"] = now - timedelta(minutes=40)
    payload["nbf"] = now - timedelta(minutes=40)
    payload["exp"] = now - timedelta(minutes=10)

    expired = sign_payload(payload)

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(expired)


def test_token_future_not_before(manager, payload):
    now = datetime.now(UTC)

    payload["nbf"] = now + timedelta(minutes=5)

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_future_issued_at(manager, payload):
    payload["iat"] = datetime.now(UTC) + timedelta(minutes=5)

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_wrong_issuer(manager, payload):
    payload["iss"] = "external-service"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_wrong_audience(manager, payload):
    payload["aud"] = "external-audience"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_wrong_token_type(manager, payload):
    payload["type"] = "refresh"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_missing_subject(manager, payload):
    payload.pop("sub")

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_missing_expiration(manager, payload):
    payload.pop("exp")

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_missing_restaurant(manager, payload):
    payload.pop("restaurant_id")

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_missing_role(manager, payload):
    payload.pop("role")

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_invalid_subject_uuid(manager, payload):
    payload["sub"] = "invalid-uuid"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_invalid_restaurant_uuid(manager, payload):
    payload["restaurant_id"] = "invalid-uuid"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_invalid_role_claim(manager, payload):
    payload["role"] = "unknown-role"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_invalid_identifier(manager, payload):
    payload["jti"] = "invalid-uuid"

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_rejects_unsigned_algorithm(manager, payload):
    unsigned = jwt.encode(
        payload,
        "",
        algorithm="none",
    )

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(unsigned)


def test_token_rejects_other_algorithm(manager, payload):
    forged = sign_payload(
        payload,
        secret=TEST_SECRET * 2,
        algorithm="HS512",
    )

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(forged)


def test_token_rejects_excessive_lifetime(manager, payload):
    payload["exp"] = payload["iat"] + 3600

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_rejects_string_timestamp(manager, payload):
    payload["iat"] = str(payload["iat"])

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


def test_token_rejects_multiple_audiences(manager, payload):
    payload["aud"] = [
        TokenManager.AUDIENCE,
        "external-service",
    ]

    with pytest.raises(AuthenticationError):
        manager.decode_access_token(sign_payload(payload))


@pytest.mark.parametrize("role", list(UserRole))
def test_token_supports_all_roles(
    manager,
    user_id,
    restaurant_id,
    role,
):
    token = manager.create_access_token(
        user_id,
        restaurant_id,
        role,
    )

    claims = manager.decode_access_token(token)

    assert claims.role == role
