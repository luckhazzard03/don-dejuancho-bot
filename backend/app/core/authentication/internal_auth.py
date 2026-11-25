from secrets import compare_digest

from app.domain.exceptions import (
    AuthenticationError,
    ValidationError,
)


class InternalAuthenticator:
    """Autenticacion de servicios internos."""

    HEADER_NAME = "X-Internal-Token"
    MIN_TOKEN_LENGTH = 32
    MAX_TOKEN_LENGTH = 512

    def __init__(self, secret_token: str) -> None:
        if not self._is_valid_format(secret_token):
            raise ValidationError(
                "Configuracion del token interno invalida.",
                field="internal_api_token",
            )

        self._secret_token = secret_token.encode("ascii")

    @classmethod
    def _is_valid_format(cls, token: str) -> bool:
        return (
            isinstance(token, str)
            and cls.MIN_TOKEN_LENGTH <= len(token) <= cls.MAX_TOKEN_LENGTH
            and token.isascii()
            and all(char.isalnum() or char in "-_" for char in token)
        )

    def verify(self, provided_token: str | None) -> bool:
        if not self._is_valid_format(provided_token):
            return False

        return compare_digest(
            self._secret_token,
            provided_token.encode("ascii"),
        )

    def authenticate(
        self,
        provided_token: str | None,
    ) -> None:
        if not self.verify(provided_token):
            raise AuthenticationError("Credenciales internas invalidas.")


class N8NWebhookCredentials:
    """Credenciales para solicitudes salientes hacia n8n."""

    HEADER_NAME = "X-Webhook-Token"

    def __init__(self, webhook_token: str) -> None:
        if not InternalAuthenticator._is_valid_format(webhook_token):
            raise ValidationError(
                "Configuracion del token de n8n invalida.",
                field="n8n_webhook_token",
            )

        self._webhook_token = webhook_token

    def build_headers(self) -> dict[str, str]:
        return {
            self.HEADER_NAME: self._webhook_token,
            "Content-Type": "application/json",
        }
