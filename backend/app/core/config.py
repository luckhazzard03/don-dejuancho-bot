from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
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
    n8n_base_url: str
    n8n_webhook_token: SecretStr
    n8n_encryption_key: SecretStr

    # WhatsApp
    whatsapp_api_version: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_business_account_id: str = ""
    whatsapp_access_token: SecretStr = SecretStr("")
    whatsapp_verify_token: SecretStr
    whatsapp_app_secret: SecretStr = SecretStr("")

    # Business
    business_name: str
    business_timezone: str = "America/Bogota"
    business_currency: str = "COP"
    business_phone: str = ""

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
