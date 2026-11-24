import logging
from logging.config import dictConfig

from app.core.config import Settings


class LoggingConfigurator:
    """Administra la configuración de logs."""

    def __init__(self, settings: Settings):
        self._settings = settings

    def configure(self) -> None:
        dictConfig(
            {
                "version": 1,
                "disable_existing_loggers": False,
                "formatters": {
                    "standard": {
                        "format": (
                            "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
                        )
                    }
                },
                "handlers": {
                    "console": {
                        "class": "logging.StreamHandler",
                        "formatter": "standard",
                        "stream": "ext://sys.stdout",
                    }
                },
                "root": {
                    "handlers": ["console"],
                    "level": self._settings.log_level,
                },
            }
        )

    @staticmethod
    def get_logger(name: str) -> logging.Logger:
        return logging.getLogger(name)
