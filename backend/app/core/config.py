from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)
from sqlalchemy.engine import URL

BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Configuración centralizada de la aplicación."""

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "Don Dejuancho API"
    app_version: str = "1.0.0"
    app_env: Literal[
        "development",
        "testing",
        "production",
    ] = "development"

    app_debug: bool = False
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"

    # PostgreSQL
    postgres_host: str
    postgres_port: int = 5432
    postgres_db: str
    postgres_user: str
    postgres_password: SecretStr

    # Security
    jwt_secret_key: SecretStr
    jwt_algorithm: Literal["HS256"] = "HS256"
    jwt_access_token_expire_minutes: int = 30
    internal_api_token: SecretStr

    # n8n
    n8n_enabled: bool = False
    n8n_webhook_path: str = "/webhook/don-dejuancho/events"
    n8n_timeout_seconds: float = Field(default=30.0, gt=0, le=120)
    n8n_base_url: str
    n8n_webhook_token: SecretStr
    n8n_encryption_key: SecretStr

    # WhatsApp
    whatsapp_enabled: bool = False
    whatsapp_timeout_seconds: float = Field(default=15.0, gt=0, le=120)
    whatsapp_webhook_max_bytes: int = Field(default=1048576, ge=1024, le=10485760)
    whatsapp_api_version: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_access_token: SecretStr = SecretStr("")
    whatsapp_verify_token: SecretStr
    whatsapp_app_secret: SecretStr = SecretStr("")

    # Workers
    worker_batch_size: int = Field(default=20, ge=1, le=100)
    worker_poll_seconds: float = Field(default=2.0, gt=0, le=60)
    worker_error_seconds: float = Field(default=10.0, gt=0, le=300)
    worker_recovery_seconds: float = Field(default=60.0, ge=10, le=600)

    # Business
    business_name: str
    business_slug: str = "don-dejuancho"
    business_timezone: str = "America/Bogota"
    business_currency: str = "COP"
    business_phone: str = ""

    @model_validator(mode="after")
    def validate_integrations(self) -> "Settings":
        """Valida credenciales cuando una integracion esta activa."""

        if self.whatsapp_enabled:
            required = {
                "WHATSAPP_API_VERSION": self.whatsapp_api_version,
                "WHATSAPP_PHONE_NUMBER_ID": self.whatsapp_phone_number_id,
                "WHATSAPP_BUSINESS_ACCOUNT_ID": (self.whatsapp_business_account_id),
                "WHATSAPP_ACCESS_TOKEN": (
                    self.whatsapp_access_token.get_secret_value()
                ),
                "WHATSAPP_VERIFY_TOKEN": (
                    self.whatsapp_verify_token.get_secret_value()
                ),
                "WHATSAPP_APP_SECRET": (self.whatsapp_app_secret.get_secret_value()),
            }

            missing = [name for name, value in required.items() if not value.strip()]

            if missing:
                raise ValueError(
                    "Configuracion WhatsApp incompleta: " + ", ".join(missing)
                )

            version = self.whatsapp_api_version

            if (
                not version.startswith("v")
                or len(version[1:].split(".")) != 2
                or not all(
                    part.isascii() and part.isdigit() for part in version[1:].split(".")
                )
            ):
                raise ValueError("Version de WhatsApp API invalida.")

            for identifier in (
                self.whatsapp_phone_number_id,
                self.whatsapp_business_account_id,
            ):
                if not identifier.isascii() or not identifier.isdigit():
                    raise ValueError("Identificador de WhatsApp invalido.")

        if self.n8n_enabled:
            if not self.n8n_base_url.startswith(("http://", "https://")):
                raise ValueError("URL de n8n invalida.")

            if not self.n8n_webhook_token.get_secret_value().strip():
                raise ValueError("Token de n8n requerido.")

            if (
                not self.n8n_webhook_path.startswith("/webhook/")
                or ".." in self.n8n_webhook_path
                or "?" in self.n8n_webhook_path
                or "#" in self.n8n_webhook_path
            ):
                raise ValueError("Ruta de webhook n8n invalida.")

        return self

    @property
    def n8n_webhook_url(self) -> str:
        return self.n8n_base_url.rstrip("/") + self.n8n_webhook_path

    @property
    def whatsapp_messages_url(self) -> str:
        if not self.whatsapp_enabled:
            raise RuntimeError("WhatsApp no esta habilitado.")

        return (
            "https://graph.facebook.com/"
            f"{self.whatsapp_api_version}/"
            f"{self.whatsapp_phone_number_id}/messages"
        )

    @property
    def database_url(self) -> URL:
        """Construye la conexión segura a PostgreSQL."""

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )

    @property
    def is_production(self) -> bool:
        """Determina si estamos en producción."""

        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Retorna una instancia reutilizable de configuración."""

    return Settings()
