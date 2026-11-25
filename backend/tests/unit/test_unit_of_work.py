from unittest.mock import MagicMock

import pytest
from sqlalchemy.orm import Session

from app.api.dependencies import get_unit_of_work
from app.db.unit_of_work import SQLAlchemyUnitOfWork
from app.domain.interfaces.unit_of_work import UnitOfWork


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def factory(session):
    return MagicMock(return_value=session)


@pytest.fixture
def uow(factory):
    return SQLAlchemyUnitOfWork(factory)


def test_interface(uow):
    assert isinstance(uow, UnitOfWork)


def test_repositories(uow, factory):
    with uow:
        for name in (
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
            assert getattr(uow, name) is not None

    factory.assert_called_once()
    assert not hasattr(uow, "orders")


def test_commit(uow, session):
    with uow:
        uow.commit()

    session.commit.assert_called_once()
    session.close.assert_called_once()


def test_no_implicit_commit(uow, session):
    with uow:
        pass

    session.commit.assert_not_called()
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_exception_rollback(uow, session):
    with pytest.raises(ValueError), uow:
        raise ValueError("Operacion fallida")

    session.commit.assert_not_called()
    session.rollback.assert_called_once()
    session.close.assert_called_once()


def test_explicit_rollback(uow, session):
    with uow:
        uow.rollback()

    session.commit.assert_not_called()
    assert session.rollback.called
    session.close.assert_called_once()


def test_commit_failure(uow, session):
    session.commit.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"), uow:
        uow.commit()

    assert session.rollback.called
    session.close.assert_called_once()


@pytest.mark.parametrize("operation", ["commit", "rollback"])
def test_inactive_transaction(uow, operation):
    with pytest.raises(RuntimeError):
        getattr(uow, operation)()


def test_nested_context(uow):
    with uow, pytest.raises(RuntimeError), uow:
        pass


def test_duplicate_commit(uow):
    with uow:
        uow.commit()

        with pytest.raises(RuntimeError):
            uow.commit()


def test_commit_after_rollback(uow):
    with uow:
        uow.rollback()

        with pytest.raises(RuntimeError):
            uow.commit()


def test_reuse(uow, factory):
    with uow:
        pass

    with uow:
        pass

    assert factory.call_count == 2


def test_dependency():
    manager = MagicMock()

    result = get_unit_of_work(manager)

    assert isinstance(result, SQLAlchemyUnitOfWork)
    manager.create_session.assert_not_called()
