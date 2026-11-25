from functools import lru_cache

from app.core.authentication import (
    InternalAuthenticator,
    N8NWebhookCredentials,
    PasswordHasher,
    TokenManager,
)
from app.core.config import get_settings
from app.core.permissions import PermissionPolicy
from app.domain.exceptions import ValidationError


@lru_cache
def get_password_hasher() -> PasswordHasher:
    return PasswordHasher()


@lru_cache
def get_token_manager() -> TokenManager:
    settings = get_settings()

    return TokenManager(
        secret_key=settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.jwt_access_token_expire_minutes,
    )


@lru_cache
def get_permission_policy() -> PermissionPolicy:
    return PermissionPolicy()


def validate_internal_credentials() -> None:
    settings = get_settings()

    secrets = (
        settings.jwt_secret_key.get_secret_value(),
        settings.internal_api_token.get_secret_value(),
        settings.n8n_webhook_token.get_secret_value(),
    )

    if len(set(secrets)) != len(secrets):
        raise ValidationError(
            "Las credenciales de seguridad deben ser independientes.",
            field="security_credentials",
        )


@lru_cache
def get_internal_authenticator() -> InternalAuthenticator:
    validate_internal_credentials()

    settings = get_settings()

    return InternalAuthenticator(
        secret_token=(settings.internal_api_token.get_secret_value()),
    )


@lru_cache
def get_n8n_webhook_credentials() -> N8NWebhookCredentials:
    validate_internal_credentials()

    settings = get_settings()

    return N8NWebhookCredentials(
        webhook_token=(settings.n8n_webhook_token.get_secret_value()),
    )
