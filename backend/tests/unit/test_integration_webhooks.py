import hashlib
import hmac
import json
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.dependencies import get_unit_of_work
from app.api.security_dependencies import require_internal_auth
from app.api.v1.endpoints import chatbot, webhooks
from app.core.config import get_settings
from app.domain.enums.event_status import EventStatus


@pytest.fixture
def settings():
    config = MagicMock()
    config.whatsapp_enabled = True
    config.whatsapp_app_secret = SecretStr("test-secret")
    config.whatsapp_verify_token = SecretStr("test-token")
    config.whatsapp_webhook_max_bytes = 1024
    config.whatsapp_phone_number_id = "123456"
    config.whatsapp_business_account_id = "987654"
    config.business_slug = "don-dejuancho"
    return config


@pytest.fixture
def uow():
    return MagicMock()


@pytest.fixture
def client(settings, uow):
    app = FastAPI()
    app.include_router(webhooks.router)
    app.include_router(chatbot.router)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    app.dependency_overrides[require_internal_auth] = lambda: None

    with TestClient(app) as test_client:
        yield test_client


def signature(body):
    digest = hmac.new(
        b"test-secret",
        body,
        hashlib.sha256,
    ).hexdigest()

    return {"X-Hub-Signature-256": f"sha256={digest}"}


def test_verify_webhook(client):
    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-token",
            "hub.challenge": "123456",
        },
    )

    assert response.status_code == 200
    assert response.text == "123456"


def test_invalid_verify_token(client):
    response = client.get(
        "/webhooks/whatsapp",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "incorrect",
            "hub.challenge": "123456",
        },
    )

    assert response.status_code == 403


def test_disabled_webhook(client, settings):
    settings.whatsapp_enabled = False

    response = client.get("/webhooks/whatsapp")

    assert response.status_code == 503


def test_missing_signature(client):
    response = client.post(
        "/webhooks/whatsapp",
        json={},
    )

    assert response.status_code == 403


def test_invalid_signature(client):
    response = client.post(
        "/webhooks/whatsapp",
        content=b"{}",
        headers=signature(b"modified"),
    )

    assert response.status_code == 403


def test_payload_too_large(client):
    body = b"x" * 2048

    response = client.post(
        "/webhooks/whatsapp",
        content=body,
        headers=signature(body),
    )

    assert response.status_code == 413


def test_invalid_json(client):
    body = b"invalid-json"

    response = client.post(
        "/webhooks/whatsapp",
        content=body,
        headers=signature(body),
    )

    assert response.status_code == 400


def test_empty_event(client):
    body = json.dumps(
        {
            "object": "whatsapp_business_account",
            "entry": [],
        }
    ).encode()

    response = client.post(
        "/webhooks/whatsapp",
        content=body,
        headers=signature(body),
    )

    assert response.status_code == 200
    assert response.json()["received"] == 0


def test_chatbot_process(client):
    event = MagicMock()
    event.id = uuid4()
    event.restaurant_id = uuid4()
    event.lock_token = uuid4()
    event.status = EventStatus.PROCESSING
    event.event_type = "message.received"

    payload = {
        "restaurant_id": str(event.restaurant_id),
        "event_id": str(event.id),
        "lock_token": str(event.lock_token),
    }

    with (
        patch("app.api.v1.endpoints.chatbot.EventService") as service,
        patch("app.api.v1.endpoints.chatbot.MessageProcessor") as processor,
    ):
        service.return_value.get_automation_event.return_value = event

        response = client.post(
            "/chatbot/process",
            json=payload,
        )

        assert response.status_code == 200
        assert response.json()["status"] == "processed"
        processor.return_value.assert_called_once_with(event)


def test_chatbot_invalid_lock(client):
    event = MagicMock()
    event.id = uuid4()
    event.restaurant_id = uuid4()
    event.lock_token = uuid4()
    event.status = EventStatus.PROCESSING
    event.event_type = "message.received"

    with patch("app.api.v1.endpoints.chatbot.EventService") as service:
        service.return_value.get_automation_event.return_value = event

        response = client.post(
            "/chatbot/process",
            json={
                "restaurant_id": str(event.restaurant_id),
                "event_id": str(event.id),
                "lock_token": str(uuid4()),
            },
        )

        assert response.status_code == 409
