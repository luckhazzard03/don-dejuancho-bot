from typing import Any

import httpx

from app.core.config import Settings
from app.domain.value_objects import PhoneNumber
from app.integrations.exceptions import (
    DeliveryUncertainError,
    IntegrationDisabledError,
    ProviderRejectedError,
    ProviderUnavailableError,
)


class WhatsAppClient:
    """Cliente HTTP de WhatsApp Cloud API."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.Client,
    ) -> None:
        self._settings = settings
        self._client = client

    def send_message(
        self,
        recipient: PhoneNumber,
        payload: dict[str, Any],
    ) -> str:
        if not self._settings.whatsapp_enabled:
            raise IntegrationDisabledError("WhatsApp no esta habilitado.")

        if not isinstance(recipient, PhoneNumber):
            raise TypeError("Destinatario invalido.")

        if payload.get("type") not in {
            "text",
            "interactive",
            "image",
            "document",
            "template",
        }:
            raise ValueError("Tipo de mensaje no soportado.")

        body = {
            **payload,
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient.whatsapp_id,
        }

        headers = {
            "Authorization": (
                "Bearer " + self._settings.whatsapp_access_token.get_secret_value()
            ),
            "Content-Type": "application/json",
        }

        try:
            response = self._client.post(
                self._settings.whatsapp_messages_url,
                json=body,
                headers=headers,
                timeout=self._settings.whatsapp_timeout_seconds,
                follow_redirects=False,
            )

        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise ProviderUnavailableError(
                "No fue posible conectar con WhatsApp."
            ) from None

        except httpx.RequestError:
            raise DeliveryUncertainError("No fue posible confirmar el envio.") from None

        if response.status_code == 429:
            raise ProviderUnavailableError("Limite de solicitudes alcanzado.")

        if response.status_code >= 500:
            raise DeliveryUncertainError("Respuesta incierta del proveedor.")

        if not response.is_success:
            raise ProviderRejectedError(
                f"Solicitud rechazada: HTTP {response.status_code}."
            )

        try:
            result = response.json()
            identifier = result["messages"][0]["id"]

        except (ValueError, KeyError, IndexError, TypeError):
            raise DeliveryUncertainError("Respuesta de WhatsApp invalida.") from None

        if not isinstance(identifier, str) or not identifier.strip():
            raise DeliveryUncertainError("Identificador de envio invalido.")

        return identifier
