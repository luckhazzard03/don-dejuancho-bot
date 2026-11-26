import pytest

from app.domain.enums.message_type import MessageType
from app.integrations.whatsapp_normalizer import (
    WhatsAppNormalizer,
)


@pytest.fixture
def normalizer():
    return WhatsAppNormalizer("123456", "987654")


def webhook(message):
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "987654",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "metadata": {
                                "phone_number_id": "123456",
                            },
                            "messages": [
                                {
                                    "id": "wamid.test",
                                    "from": "573001234567",
                                    "timestamp": "1700000000",
                                    **message,
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


def test_normalize_text(normalizer):
    messages = normalizer.normalize(
        webhook(
            {
                "type": "text",
                "text": {"body": "Hola"},
            }
        )
    )

    assert len(messages) == 1
    assert messages[0].message_type == MessageType.TEXT
    assert messages[0].payload == {
        "text": "Hola",
        "action_id": None,
    }


@pytest.mark.parametrize(
    "reply_type",
    ["button_reply", "list_reply"],
)
def test_normalize_interactive(normalizer, reply_type):
    messages = normalizer.normalize(
        webhook(
            {
                "type": "interactive",
                "interactive": {
                    "type": reply_type,
                    reply_type: {
                        "id": "menu",
                        "title": "Ver menu",
                    },
                },
            }
        )
    )

    assert messages[0].action_id == "menu"
    assert messages[0].message_type == MessageType.INTERACTIVE


def test_normalize_template_button(normalizer):
    messages = normalizer.normalize(
        webhook(
            {
                "type": "button",
                "button": {
                    "payload": "menu",
                    "text": "Ver menu",
                },
            }
        )
    )

    assert messages[0].message_type == MessageType.BUTTON
    assert messages[0].action_id == "menu"


@pytest.mark.parametrize(
    "message_type",
    ["image", "audio", "video", "document", "unknown"],
)
def test_unsupported_message(normalizer, message_type):
    assert normalizer.normalize(webhook({"type": message_type})) == ()


def test_foreign_business_account(normalizer):
    payload = webhook({"type": "text"})
    payload["entry"][0]["id"] = "999999"

    with pytest.raises(ValueError):
        normalizer.normalize(payload)


def test_foreign_phone_number(normalizer):
    payload = webhook({"type": "text"})

    value = payload["entry"][0]["changes"][0]["value"]
    value["metadata"]["phone_number_id"] = "999999"

    with pytest.raises(ValueError):
        normalizer.normalize(payload)


def test_invalid_object(normalizer):
    with pytest.raises(ValueError):
        normalizer.normalize({"object": "invalid"})


def test_empty_text(normalizer):
    with pytest.raises(ValueError):
        normalizer.normalize(
            webhook(
                {
                    "type": "text",
                    "text": {"body": ""},
                }
            )
        )


def test_status_only_webhook(normalizer):
    payload = webhook({"type": "text"})
    value = payload["entry"][0]["changes"][0]["value"]
    del value["messages"]
    value["statuses"] = [{"id": "wamid.test", "status": "read"}]

    assert normalizer.normalize(payload) == ()
