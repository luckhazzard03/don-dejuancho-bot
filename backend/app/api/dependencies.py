from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db.session import (
    DatabaseManager,
    get_database_manager,
)
from app.db.unit_of_work import SQLAlchemyUnitOfWork
from app.domain.interfaces.unit_of_work import UnitOfWork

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


def get_unit_of_work(
    manager: DatabaseManagerDep,
) -> UnitOfWork:
    return SQLAlchemyUnitOfWork(manager.create_session)


UnitOfWorkDep = Annotated[
    UnitOfWork,
    Depends(get_unit_of_work),
]
