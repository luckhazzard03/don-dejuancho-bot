from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings


class DatabaseManager:
    """Administra conexiones y sesiones de PostgreSQL."""

    def __init__(self, settings: Settings):
        self._settings = settings

        self._engine = create_engine(
            self._settings.database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
            pool_timeout=30,
            pool_recycle=1800,
            connect_args={"connect_timeout": 5},
            echo=False,
        )

        self._session_factory = sessionmaker(
            bind=self._engine,
            class_=Session,
            autoflush=False,
            expire_on_commit=False,
        )

    @property
    def engine(self) -> Engine:
        return self._engine

    def create_session(self) -> Session:
        """Crea una nueva sesión de base de datos."""

        return self._session_factory()

    def check_connection(self) -> bool:
        """Verifica la disponibilidad de PostgreSQL."""

        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return True

    def dispose(self) -> None:
        """Libera las conexiones del pool."""

        self._engine.dispose()


@lru_cache(maxsize=1)
def get_database_manager() -> DatabaseManager:
    return DatabaseManager(get_settings())
