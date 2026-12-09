from collections.abc import Callable
from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session

from app.domain.interfaces.unit_of_work import UnitOfWork
from app.repositories import (
    SQLAlchemyCartRepository,
    SQLAlchemyCategoryRepository,
    SQLAlchemyConversationRepository,
    SQLAlchemyCustomerRepository,
    SQLAlchemyEventRepository,
    SQLAlchemyModifierRepository,
    SQLAlchemyOrderRepository,
    SQLAlchemyPaymentRepository,
    SQLAlchemyProductRepository,
    SQLAlchemyRestaurantRepository,
    SQLAlchemyTenantRepository,
    SQLAlchemyUserRepository,
)


class SQLAlchemyUnitOfWork(UnitOfWork):
    """Coordina repositorios mediante una sesion compartida."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
    ) -> None:
        self._session_factory = session_factory
        self._session: Session | None = None
        self._finished = False

    def _require_transaction(self) -> Session:
        if self._session is None:
            raise RuntimeError("Unit of Work no esta activo.")

        if self._finished:
            raise RuntimeError("La transaccion ya finalizo.")

        return self._session

    def __enter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("Unit of Work ya esta activo.")

        session = self._session_factory()
        self._session = session
        self._finished = False

        try:
            self.tenants = SQLAlchemyTenantRepository(session)
            self.restaurants = SQLAlchemyRestaurantRepository(session)
            self.categories = SQLAlchemyCategoryRepository(session)
            self.products = SQLAlchemyProductRepository(session)
            self.modifiers = SQLAlchemyModifierRepository(session)
            self.customers = SQLAlchemyCustomerRepository(session)
            self.users = SQLAlchemyUserRepository(session)
            self.carts = SQLAlchemyCartRepository(session)
            self.orders = SQLAlchemyOrderRepository(session)
            self.payments = SQLAlchemyPaymentRepository(session)
            self.conversations = SQLAlchemyConversationRepository(session)
            self.events = SQLAlchemyEventRepository(session)

        except BaseException:
            try:
                session.close()
            finally:
                self._session = None
            raise

        return self

    def commit(self) -> None:
        session = self._require_transaction()

        try:
            session.commit()
        except BaseException:
            try:
                session.rollback()
            finally:
                self._finished = True
            raise

        self._finished = True

    def rollback(self) -> None:
        session = self._require_transaction()

        try:
            session.rollback()
        finally:
            self._finished = True

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session = self._session

        if session is None:
            raise RuntimeError("Unit of Work no esta activo.")

        try:
            session.rollback()
        finally:
            try:
                session.close()
            finally:
                self._session = None
                self._finished = True

                for name in (
                    "tenants",
                    "restaurants",
                    "categories",
                    "products",
                    "modifiers",
                    "customers",
                    "users",
                    "carts",
                    "orders",
                    "payments",
                    "conversations",
                    "events",
                ):
                    self.__dict__.pop(name, None)
