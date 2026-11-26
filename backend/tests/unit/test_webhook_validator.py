import hashlib
import hmac

import pytest

from app.integrations.webhook_validator import WebhookValidator

APP_SECRET = "test-app-secret"
VERIFY_TOKEN = "test-verify-token"
BODY = b'{"object":"whatsapp_business_account"}'


@pytest.fixture
def validator():
    return WebhookValidator(
        app_secret=APP_SECRET,
        verify_token=VERIFY_TOKEN,
    )


def sign(body: bytes, secret: str = APP_SECRET) -> str:
    digest = hmac.new(
        secret.encode("utf-8"),
        body,
        hashlib.sha256,
    ).hexdigest()

    return f"sha256={digest}"


def test_valid_signature(validator):
    assert validator.verify_signature(BODY, sign(BODY))


def test_modified_body_is_rejected(validator):
    assert not validator.verify_signature(
        BODY + b" ",
        sign(BODY),
    )


def test_wrong_secret_is_rejected(validator):
    assert not validator.verify_signature(
        BODY,
        sign(BODY, "wrong-secret"),
    )


@pytest.mark.parametrize(
    "signature",
    [
        None,
        "",
        "invalid",
        "sha256=123",
        "sha256=" + "z" * 64,
        "sha1=" + "a" * 64,
    ],
)
def test_invalid_signature(validator, signature):
    assert not validator.verify_signature(
        BODY,
        signature,
    )


def test_valid_challenge(validator):
    assert (
        validator.verify_challenge(
            "subscribe",
            VERIFY_TOKEN,
            "123456789",
        )
        == "123456789"
    )


@pytest.mark.parametrize(
    ("mode", "token", "challenge"),
    [
        ("unsubscribe", VERIFY_TOKEN, "123"),
        ("subscribe", "wrong-token", "123"),
        ("subscribe", None, "123"),
        ("subscribe", VERIFY_TOKEN, None),
        ("subscribe", VERIFY_TOKEN, ""),
    ],
)
def test_invalid_challenge(
    validator,
    mode,
    token,
    challenge,
):
    assert (
        validator.verify_challenge(
            mode,
            token,
            challenge,
        )
        is None
    )


@pytest.mark.parametrize(
    ("secret", "token"),
    [
        ("", VERIFY_TOKEN),
        (APP_SECRET, ""),
    ],
)
def test_empty_credentials(secret, token):
    with pytest.raises(ValueError):
        WebhookValidator(secret, token)
