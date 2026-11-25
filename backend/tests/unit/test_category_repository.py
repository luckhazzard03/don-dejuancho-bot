from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.category import Category
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.category_repository import CategoryRepository
from app.mappers.category_mapper import CategoryMapper
from app.models.category import Category as CategoryModel
from app.repositories.category_repository import (
    SQLAlchemyCategoryRepository,
)


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def mapper():
    return CategoryMapper()


@pytest.fixture
def repository(session, mapper):
    return SQLAlchemyCategoryRepository(session, mapper)


@pytest.fixture
def category():
    return Category(
        id=uuid4(),
        restaurant_id=uuid4(),
        name="Hamburguesas",
        description="Hamburguesas de la casa",
        sort_order=1,
        active=True,
    )


@pytest.fixture
def model(category, mapper):
    return mapper.to_model(category)


def get_statement(session):
    return session.scalars.call_args.args[0]


def get_sql(session):
    statement = get_statement(session)

    return str(
        statement.compile(
            dialect=postgresql.dialect(),
        )
    )


def get_params(session):
    return (
        get_statement(session)
        .compile(
            dialect=postgresql.dialect(),
        )
        .params
    )


def test_implements_contract(repository):
    assert isinstance(repository, CategoryRepository)


def test_default_mapper(session):
    repository = SQLAlchemyCategoryRepository(session)

    assert isinstance(repository._mapper, CategoryMapper)


def test_get_by_id(repository, session, category, model):
    session.scalars.return_value.one_or_none.return_value = model

    result = repository.get_by_id(
        category.restaurant_id,
        category.id,
    )

    assert result == category


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_get_by_id_filters(repository, session, category):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_id(
        category.restaurant_id,
        category.id,
    )

    sql = get_sql(session)
    params = get_params(session)

    assert "categories.restaurant_id =" in sql
    assert "categories.id =" in sql
    assert category.restaurant_id in params.values()
    assert category.id in params.values()


def test_add(repository, session, category):
    repository.add(category)

    model = session.add.call_args.args[0]

    assert isinstance(model, CategoryModel)
    assert model.id == category.id
    assert model.name == category.name
    assert model.restaurant_id == category.restaurant_id

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update(repository, session, category, model):
    session.scalars.return_value.one_or_none.return_value = model

    category.rename("Combos")
    repository.update(category)

    assert model.name == "Combos"

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_not_found(repository, session, category):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(category)

    session.flush.assert_not_called()


def test_update_filters(repository, session, category, model):
    session.scalars.return_value.one_or_none.return_value = model

    repository.update(category)

    params = get_params(session)

    assert category.restaurant_id in params.values()
    assert category.id in params.values()


def test_list_categories(repository, session, category, model):
    session.scalars.return_value.all.return_value = [model]

    result = repository.list_by_restaurant(
        category.restaurant_id,
    )

    assert result == [category]


def test_list_empty(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_by_restaurant(uuid4()) == []


def test_list_active_only(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "categories.active IS true" in get_sql(session)


def test_list_includes_inactive(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        active_only=False,
    )

    assert "categories.active IS true" not in get_sql(session)


def test_list_restaurant_filter(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(restaurant_id)

    assert restaurant_id in get_params(session).values()


def test_list_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert (
        "ORDER BY categories.sort_order ASC, categories.name ASC, categories.id ASC"
    ) in get_sql(session)


def test_list_pagination(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        limit=20,
        offset=40,
    )

    params = get_params(session)

    assert 20 in params.values()
    assert 40 in params.values()
    assert "LIMIT" in get_sql(session)
    assert "OFFSET" in get_sql(session)


@pytest.mark.parametrize("limit", [0, -1, 501, True, 1.5])
def test_invalid_limit(repository, session, limit):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(uuid4(), limit=limit)

    session.scalars.assert_not_called()


@pytest.mark.parametrize("offset", [-1, True, 1.5])
def test_invalid_offset(repository, session, offset):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(uuid4(), offset=offset)

    session.scalars.assert_not_called()


def test_get_by_name(repository, session, category, model):
    session.scalars.return_value.one_or_none.return_value = model

    result = repository.get_by_name(
        category.restaurant_id,
        category.name,
    )

    assert result == category


def test_get_by_name_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_name(uuid4(), "Combos") is None


def test_get_by_name_filters(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_name(restaurant_id, "  Combos  ")

    params = get_params(session)

    assert restaurant_id in params.values()
    assert "Combos" in params.values()


def test_exists_by_name(repository, session, category):
    session.scalars.return_value.first.return_value = category.id

    assert repository.exists_by_name(
        category.restaurant_id,
        category.name,
    )


def test_exists_by_name_false(repository, session):
    session.scalars.return_value.first.return_value = None

    assert not repository.exists_by_name(uuid4(), "Combos")


def test_exists_by_name_filters(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.first.return_value = None

    repository.exists_by_name(restaurant_id, "  Combos  ")

    params = get_params(session)

    assert restaurant_id in params.values()
    assert "Combos" in params.values()


def test_exists_excludes_id(repository, session, category):
    session.scalars.return_value.first.return_value = None

    repository.exists_by_name(
        category.restaurant_id,
        category.name,
        exclude_id=category.id,
    )

    assert "categories.id !=" in get_sql(session)
    assert category.id in get_params(session).values()


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error_propagates(repository, session, category):
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(category)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
