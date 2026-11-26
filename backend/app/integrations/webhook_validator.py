import hashlib
import hmac
import re


class WebhookValidator:
    """Valida solicitudes y firmas de WhatsApp Cloud API."""

    def __init__(
        self,
        app_secret: str,
        verify_token: str,
    ) -> None:
        if not app_secret.strip():
            raise ValueError("App secret requerido.")

        if not verify_token.strip():
            raise ValueError("Verify token requerido.")

        self._app_secret = app_secret.encode("utf-8")
        self._verify_token = verify_token.encode("utf-8")

    def verify_signature(
        self,
        body: bytes,
        signature: str | None,
    ) -> bool:
        """Verifica HMAC sobre el cuerpo original."""

        if not isinstance(body, bytes):
            return False

        if not isinstance(signature, str):
            return False

        if (
            re.fullmatch(
                r"sha256=[0-9a-fA-F]{64}",
                signature,
            )
            is None
        ):
            return False

        expected = hmac.new(
            self._app_secret,
            body,
            hashlib.sha256,
        ).hexdigest()

        received = signature.removeprefix("sha256=").lower()

        return hmac.compare_digest(
            expected,
            received,
        )

    def verify_challenge(
        self,
        mode: str | None,
        token: str | None,
        challenge: str | None,
    ) -> str | None:
        """Valida el registro inicial del webhook."""

        if mode != "subscribe":
            return None

        if not isinstance(token, str):
            return None

        if not isinstance(challenge, str) or not challenge or len(challenge) > 1024:
            return None

        if not hmac.compare_digest(
            self._verify_token,
            token.encode("utf-8"),
        ):
            return None

        return challenge
