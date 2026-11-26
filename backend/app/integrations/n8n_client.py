import httpx

from app.core.authentication.internal_auth import (
    N8NWebhookCredentials,
)
from app.core.config import Settings
from app.domain.entities.event import AutomationEvent
from app.integrations.exceptions import (
    IntegrationDisabledError,
    ProviderRejectedError,
    ProviderUnavailableError,
)


class N8NClient:
    """Cliente HTTP para orquestacion de eventos."""

    def __init__(
        self,
        settings: Settings,
        client: httpx.Client,
    ) -> None:
        self._settings = settings
        self._client = client

    def __call__(
        self,
        event: AutomationEvent,
    ) -> None:
        if not self._settings.n8n_enabled:
            raise IntegrationDisabledError("n8n no esta habilitado.")

        if event.event_type != "message.received" or event.lock_token is None:
            raise ValueError("Evento no valido para n8n.")

        credentials = N8NWebhookCredentials(
            self._settings.n8n_webhook_token.get_secret_value()
        )

        payload = {
            "restaurant_id": str(event.restaurant_id),
            "event_id": str(event.id),
            "lock_token": str(event.lock_token),
        }

        try:
            response = self._client.post(
                self._settings.n8n_webhook_url,
                json=payload,
                headers=credentials.build_headers(),
                timeout=self._settings.n8n_timeout_seconds,
                follow_redirects=False,
            )

        except httpx.RequestError:
            raise ProviderUnavailableError("No fue posible conectar con n8n.") from None

        if response.status_code >= 500 or response.status_code == 429:
            raise ProviderUnavailableError("n8n no se encuentra disponible.")

        if not response.is_success:
            raise ProviderRejectedError(
                f"n8n rechazo la solicitud: HTTP {response.status_code}."
            )

        try:
            result = response.json()

        except ValueError:
            raise ProviderUnavailableError("Respuesta de n8n invalida.") from None

        if (
            not isinstance(result, dict)
            or result.get("status") != "processed"
            or result.get("event_id") != str(event.id)
        ):
            raise ProviderUnavailableError("Procesamiento no confirmado por n8n.")
