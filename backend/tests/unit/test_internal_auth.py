from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from app.core import security
from app.core.authentication import (
    InternalAuthenticator,
    N8NWebhookCredentials,
)
from app.domain.exceptions import (
    AuthenticationError,
    ValidationError,
)

INTERNAL_TOKEN = "internal-test-token-" + "a" * 48
WEBHOOK_TOKEN = "webhook-test-token-" + "b" * 48
JWT_SECRET = "jwt-test-secret-" + "c" * 64


@pytest.fixture
def authenticator():
    return InternalAuthenticator(INTERNAL_TOKEN)


@pytest.fixture
def webhook_credentials():
    return N8NWebhookCredentials(WEBHOOK_TOKEN)


@pytest.fixture
def settings(monkeypatch):
    configuration = SimpleNamespace(
        jwt_secret_key=SecretStr(JWT_SECRET),
        internal_api_token=SecretStr(INTERNAL_TOKEN),
        n8n_webhook_token=SecretStr(WEBHOOK_TOKEN),
    )

    monkeypatch.setattr(
        security,
        "get_settings",
        lambda: configuration,
    )

    security.get_internal_authenticator.cache_clear()
    security.get_n8n_webhook_credentials.cache_clear()

    yield configuration

    security.get_internal_authenticator.cache_clear()
    security.get_n8n_webhook_credentials.cache_clear()


def test_internal_authenticator_creation(authenticator):
    assert isinstance(
        authenticator,
        InternalAuthenticator,
    )


def test_internal_header_name():
    assert InternalAuthenticator.HEADER_NAME == "X-Internal-Token"


@pytest.mark.parametrize(
    "token",
    [
        "",
        None,
        123,
        "short-token",
        "a" * 513,
        " " * 40,
        "a" * 40 + "\n",
        "a" * 40 + "ñ",
        "a" * 40 + "@",
    ],
)
def test_internal_invalid_configuration(token):
    with pytest.raises(ValidationError):
        InternalAuthenticator(token)


def test_internal_minimum_length():
    authenticator = InternalAuthenticator("a" * 32)

    assert authenticator.verify("a" * 32)


def test_internal_maximum_length():
    authenticator = InternalAuthenticator("a" * 512)

    assert authenticator.verify("a" * 512)


def test_internal_correct_token(authenticator):
    assert authenticator.verify(INTERNAL_TOKEN)


def test_internal_wrong_token(authenticator):
    assert not authenticator.verify(WEBHOOK_TOKEN)


def test_internal_missing_token(authenticator):
    assert not authenticator.verify(None)


def test_internal_empty_token(authenticator):
    assert not authenticator.verify("")


def test_internal_case_sensitive(authenticator):
    assert not authenticator.verify(INTERNAL_TOKEN.upper())


def test_internal_rejects_prefix(authenticator):
    assert not authenticator.verify("Bearer " + INTERNAL_TOKEN)


def test_internal_rejects_whitespace(authenticator):
    assert not authenticator.verify(INTERNAL_TOKEN + " ")


def test_internal_rejects_partial_token(authenticator):
    assert not authenticator.verify(INTERNAL_TOKEN[:-1])


def test_internal_rejects_oversized_token(authenticator):
    assert not authenticator.verify("a" * 513)


def test_internal_rejects_non_ascii(authenticator):
    assert not authenticator.verify("ñ" * 40)


def test_internal_rejects_invalid_type(authenticator):
    assert not authenticator.verify(123)


def test_internal_authentication_success(authenticator):
    assert authenticator.authenticate(INTERNAL_TOKEN) is None


def test_internal_authentication_denied(authenticator):
    with pytest.raises(AuthenticationError):
        authenticator.authenticate(WEBHOOK_TOKEN)


def test_internal_authentication_missing(authenticator):
    with pytest.raises(AuthenticationError):
        authenticator.authenticate(None)


def test_internal_error_does_not_expose_token(authenticator):
    with pytest.raises(AuthenticationError) as error:
        authenticator.authenticate(WEBHOOK_TOKEN)

    assert INTERNAL_TOKEN not in str(error.value)
    assert WEBHOOK_TOKEN not in str(error.value)


def test_webhook_credentials_creation(webhook_credentials):
    assert isinstance(
        webhook_credentials,
        N8NWebhookCredentials,
    )


def test_webhook_header_name():
    assert N8NWebhookCredentials.HEADER_NAME == "X-Webhook-Token"


def test_webhook_build_headers(webhook_credentials):
    headers = webhook_credentials.build_headers()

    assert headers == {
        "X-Webhook-Token": WEBHOOK_TOKEN,
        "Content-Type": "application/json",
    }


def test_webhook_headers_are_independent(webhook_credentials):
    headers = webhook_credentials.build_headers()
    headers["X-Webhook-Token"] = "modified"

    assert webhook_credentials.build_headers()["X-Webhook-Token"] == WEBHOOK_TOKEN


@pytest.mark.parametrize(
    "token",
    ["", None, "short", "a" * 513],
)
def test_webhook_invalid_configuration(token):
    with pytest.raises(ValidationError):
        N8NWebhookCredentials(token)


def test_independent_credentials(settings):
    security.validate_internal_credentials()


def test_duplicate_internal_and_webhook_credentials(settings):
    settings.n8n_webhook_token = SecretStr(INTERNAL_TOKEN)

    with pytest.raises(ValidationError):
        security.validate_internal_credentials()


def test_duplicate_jwt_and_internal_credentials(settings):
    settings.internal_api_token = SecretStr(JWT_SECRET)

    with pytest.raises(ValidationError):
        security.validate_internal_credentials()


def test_duplicate_jwt_and_webhook_credentials(settings):
    settings.n8n_webhook_token = SecretStr(JWT_SECRET)

    with pytest.raises(ValidationError):
        security.validate_internal_credentials()


def test_internal_dependency(settings):
    authenticator = security.get_internal_authenticator()

    assert authenticator.verify(INTERNAL_TOKEN)


def test_webhook_dependency(settings):
    credentials = security.get_n8n_webhook_credentials()

    assert credentials.build_headers()["X-Webhook-Token"] == WEBHOOK_TOKEN


def test_internal_dependency_cached(settings):
    first = security.get_internal_authenticator()
    second = security.get_internal_authenticator()

    assert first is second


def test_webhook_dependency_cached(settings):
    first = security.get_n8n_webhook_credentials()
    second = security.get_n8n_webhook_credentials()

    assert first is second


def test_internal_rejects_webhook_credentials(settings):
    authenticator = security.get_internal_authenticator()

    assert not authenticator.verify(WEBHOOK_TOKEN)
