import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture
def configuration():
    return {
        "_env_file": None,
        "postgres_host": "localhost",
        "postgres_db": "test_db",
        "postgres_user": "test_user",
        "postgres_password": "test-password",
        "jwt_secret_key": "test-jwt-secret",
        "internal_api_token": "test-internal-token",
        "n8n_base_url": "http://localhost:5679",
        "n8n_webhook_token": "test-n8n-token",
        "n8n_encryption_key": "test-encryption-key",
        "whatsapp_enabled": False,
        "n8n_enabled": False,
        "whatsapp_api_version": "",
        "whatsapp_phone_number_id": "",
        "whatsapp_business_account_id": "",
        "whatsapp_access_token": "",
        "whatsapp_verify_token": "test-verify-token",
        "whatsapp_app_secret": "",
        "business_name": "Don Dejuancho",
    }


def test_development_without_whatsapp_number(configuration):
    settings = Settings(**configuration)

    assert settings.whatsapp_enabled is False
    assert settings.n8n_enabled is False


def test_whatsapp_requires_credentials(configuration):
    configuration["whatsapp_enabled"] = True

    with pytest.raises(ValidationError):
        Settings(**configuration)


def test_whatsapp_url(configuration):
    configuration.update(
        whatsapp_enabled=True,
        whatsapp_api_version="v99.0",
        whatsapp_phone_number_id="123456789",
        whatsapp_business_account_id="987654321",
        whatsapp_access_token="test-access-token",
        whatsapp_app_secret="test-app-secret",
    )

    settings = Settings(**configuration)

    assert settings.whatsapp_messages_url == (
        "https://graph.facebook.com/v99.0/123456789/messages"
    )


def test_disabled_whatsapp_url(configuration):
    settings = Settings(**configuration)

    with pytest.raises(RuntimeError):
        _ = settings.whatsapp_messages_url


def test_n8n_webhook_url(configuration):
    configuration.update(
        n8n_enabled=True,
        n8n_webhook_path="/webhook/don-dejuancho/events",
    )

    settings = Settings(**configuration)

    assert settings.n8n_webhook_url == (
        "http://localhost:5679/webhook/don-dejuancho/events"
    )


def test_n8n_requires_token(configuration):
    configuration.update(
        n8n_enabled=True,
        n8n_webhook_token="",
    )

    with pytest.raises(ValidationError):
        Settings(**configuration)


def test_invalid_timeout(configuration):
    configuration["whatsapp_timeout_seconds"] = 0

    with pytest.raises(ValidationError):
        Settings(**configuration)
