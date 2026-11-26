import json
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr

from app.integrations.exceptions import (
    IntegrationDisabledError,
    ProviderRejectedError,
    ProviderUnavailableError,
)
from app.integrations.n8n_client import N8NClient


@pytest.fixture
def settings():
    config = MagicMock()
    config.n8n_enabled = True
    config.n8n_webhook_url = "http://localhost:5679/webhook/don-dejuancho/events"
    config.n8n_webhook_token = SecretStr("a" * 48)
    config.n8n_timeout_seconds = 30
    return config


@pytest.fixture
def event():
    result = MagicMock()
    result.id = uuid4()
    result.restaurant_id = uuid4()
    result.lock_token = uuid4()
    result.event_type = "message.received"
    return result


def test_successful_processing(settings, event):
    def handler(request):
        assert request.headers["X-Webhook-Token"] == "a" * 48

        assert json.loads(request.content) == {
            "restaurant_id": str(event.restaurant_id),
            "event_id": str(event.id),
            "lock_token": str(event.lock_token),
        }

        return httpx.Response(
            200,
            json={
                "status": "processed",
                "event_id": str(event.id),
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        N8NClient(settings, client)(event)


@pytest.mark.parametrize(
    ("status", "exception"),
    [
        (400, ProviderRejectedError),
        (401, ProviderRejectedError),
        (403, ProviderRejectedError),
        (429, ProviderUnavailableError),
        (500, ProviderUnavailableError),
    ],
)
def test_provider_errors(
    settings,
    event,
    status,
    exception,
):
    def handler(request):
        return httpx.Response(status, json={})

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(exception),
    ):
        N8NClient(settings, client)(event)


def test_disabled(settings, event):
    settings.n8n_enabled = False
    client = MagicMock()

    with pytest.raises(IntegrationDisabledError):
        N8NClient(settings, client)(event)

    client.post.assert_not_called()


def test_missing_lock(settings, event):
    event.lock_token = None
    client = MagicMock()

    with pytest.raises(ValueError):
        N8NClient(settings, client)(event)

    client.post.assert_not_called()


def test_invalid_confirmation(settings, event):
    def handler(request):
        return httpx.Response(
            200,
            json={
                "status": "processed",
                "event_id": str(uuid4()),
            },
        )

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ProviderUnavailableError),
    ):
        N8NClient(settings, client)(event)


def test_timeout(settings, event):
    def handler(request):
        raise httpx.ReadTimeout("Test timeout")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ProviderUnavailableError),
    ):
        N8NClient(settings, client)(event)
