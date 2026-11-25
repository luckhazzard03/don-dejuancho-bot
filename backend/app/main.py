from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import LoggingConfigurator


class ApplicationFactory:
    """Construye y configura la aplicación FastAPI."""

    def __init__(self, settings: Settings):
        self._settings = settings

        self._logging = LoggingConfigurator(settings)
        self._logging.configure()

        self._logger = self._logging.get_logger(__name__)

    @asynccontextmanager
    async def lifespan(self, app: FastAPI):
        self._logger.info(
            "Iniciando %s",
            self._settings.app_name,
        )

        yield

        self._logger.info(
            "Finalizando aplicación",
        )

    def create(self) -> FastAPI:
        app = FastAPI(
            title=self._settings.app_name,
            version=self._settings.app_version,
            description=(
                "API REST para la gestión de pedidos y automatización de Don Dejuancho."
            ),
            debug=(self._settings.app_debug and not self._settings.is_production),
            lifespan=self.lifespan,
            docs_url=(None if self._settings.is_production else "/docs"),
            redoc_url=(None if self._settings.is_production else "/redoc"),
            openapi_url=(None if self._settings.is_production else "/openapi.json"),
        )

        register_exception_handlers(app)

        app.include_router(
            api_router,
            prefix=self._settings.api_v1_prefix,
        )

        return app


def create_app() -> FastAPI:
    return ApplicationFactory(get_settings()).create()


app = create_app()
