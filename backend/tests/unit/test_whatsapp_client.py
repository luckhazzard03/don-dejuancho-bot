import json
from unittest.mock import MagicMock

import httpx
import pytest
from pydantic import SecretStr

from app.domain.value_objects import PhoneNumber
from app.integrations.exceptions import (
    DeliveryUncertainError,
    IntegrationDisabledError,
    ProviderRejectedError,
    ProviderUnavailableError,
)
from app.integrations.whatsapp_client import WhatsAppClient


@pytest.fixture
def settings():
    config = MagicMock()
    config.whatsapp_enabled = True
    config.whatsapp_access_token = SecretStr("test-token")
    config.whatsapp_messages_url = "https://graph.facebook.com/v99.0/123/messages"
    config.whatsapp_timeout_seconds = 15
    return config


@pytest.fixture
def recipient():
    return PhoneNumber("3001234567")


PAYLOAD = {
    "type": "text",
    "text": {"body": "Hola"},
}


def test_send_message(settings, recipient):
    def handler(request):
        body = json.loads(request.content)

        assert body["to"] == "573001234567"
        assert body["messaging_product"] == "whatsapp"
        assert body["type"] == "text"
        assert request.headers["Authorization"] == "Bearer test-token"

        return httpx.Response(
            200,
            json={"messages": [{"id": "wamid.success"}]},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        gateway = WhatsAppClient(settings, client)

        assert (
            gateway.send_message(
                recipient,
                PAYLOAD,
            )
            == "wamid.success"
        )


@pytest.mark.parametrize(
    ("status", "exception"),
    [
        (400, ProviderRejectedError),
        (401, ProviderRejectedError),
        (403, ProviderRejectedError),
        (429, ProviderUnavailableError),
        (500, DeliveryUncertainError),
        (503, DeliveryUncertainError),
    ],
)
def test_provider_errors(
    settings,
    recipient,
    status,
    exception,
):
    def handler(request):
        return httpx.Response(status, json={})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        gateway = WhatsAppClient(settings, client)

        with pytest.raises(exception):
            gateway.send_message(recipient, PAYLOAD)


@pytest.mark.parametrize(
    ("error", "exception"),
    [
        (httpx.ConnectTimeout, ProviderUnavailableError),
        (httpx.ReadTimeout, DeliveryUncertainError),
        (httpx.ConnectError, ProviderUnavailableError),
    ],
)
def test_network_errors(
    settings,
    recipient,
    error,
    exception,
):
    def handler(request):
        raise error("Test network error")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        gateway = WhatsAppClient(settings, client)

        with pytest.raises(exception):
            gateway.send_message(recipient, PAYLOAD)


def test_disabled_integration(settings, recipient):
    settings.whatsapp_enabled = False
    client = MagicMock()
    gateway = WhatsAppClient(settings, client)

    with pytest.raises(IntegrationDisabledError):
        gateway.send_message(recipient, PAYLOAD)

    client.post.assert_not_called()


def test_invalid_provider_response(settings, recipient):
    def handler(request):
        return httpx.Response(200, json={"messages": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        gateway = WhatsAppClient(settings, client)

        with pytest.raises(DeliveryUncertainError):
            gateway.send_message(recipient, PAYLOAD)


def test_unsupported_message_type(settings, recipient):
    client = MagicMock()
    gateway = WhatsAppClient(settings, client)

    with pytest.raises(ValueError):
        gateway.send_message(
            recipient,
            {"type": "invalid"},
        )

    client.post.assert_not_called()
