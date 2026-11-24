from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import (
    DatabaseManager,
    get_database_manager,
)

DatabaseManagerDep = Annotated[
    DatabaseManager,
    Depends(get_database_manager),
]


def get_db(
    manager: DatabaseManagerDep,
) -> Generator[Session, None, None]:
    """Proporciona una sesión por petición HTTP."""

    session = manager.create_session()

    try:
        yield session

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()


DatabaseSessionDep = Annotated[
    Session,
    Depends(get_db),
]
