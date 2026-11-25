from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.product import Product
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.product_repository import ProductRepository
from app.domain.value_objects import Money
from app.mappers.product_mapper import ProductMapper
from app.repositories import SQLAlchemyProductRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def mapper():
    return ProductMapper()


@pytest.fixture
def repository(session, mapper):
    return SQLAlchemyProductRepository(session, mapper)


@pytest.fixture
def product():
    return Product(
        id=uuid4(),
        restaurant_id=uuid4(),
        category_id=uuid4(),
        name="Hamburguesa especial",
        description="Carne y queso",
        price=Money("18000"),
        active=True,
        available=True,
        price_verified=True,
    )


@pytest.fixture
def model(product, mapper):
    return mapper.to_model(product)


def statement(session):
    return session.scalars.call_args.args[0]


def sql(session):
    return str(
        statement(session).compile(
            dialect=postgresql.dialect(),
        )
    )


def params(session):
    return (
        statement(session)
        .compile(
            dialect=postgresql.dialect(),
        )
        .params
    )


def test_contract(repository):
    assert isinstance(repository, ProductRepository)


def test_default_mapper(session):
    repository = SQLAlchemyProductRepository(session)
    assert isinstance(repository._mapper, ProductMapper)


def test_get_by_id(repository, session, product, model):
    session.scalars.return_value.one_or_none.return_value = model

    assert (
        repository.get_by_id(
            product.restaurant_id,
            product.id,
        )
        == product
    )

    assert product.restaurant_id in params(session).values()
    assert product.id in params(session).values()


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_add(repository, session, product):
    repository.add(product)

    model = session.add.call_args.args[0]

    assert model.id == product.id
    assert model.price == product.price.amount

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update(repository, session, product, model):
    session.scalars.return_value.one_or_none.return_value = model

    product.change_price(Money("20000"))
    repository.update(product)

    assert model.price == product.price.amount
    assert model.price_verified is False

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_not_found(repository, session, product):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(product)

    session.flush.assert_not_called()


def test_list_by_restaurant(repository, session, product, model):
    session.scalars.return_value.all.return_value = [model]

    assert repository.list_by_restaurant(
        product.restaurant_id,
    ) == [product]


def test_empty_list(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_by_restaurant(uuid4()) == []


def test_sellable_filters(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    query = sql(session)

    assert "products.active IS true" in query
    assert "products.available IS true" in query
    assert "products.price_verified IS true" in query
    assert "products.price >" in query
    assert 0 in params(session).values()


def test_include_unsellable(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        sellable_only=False,
    )

    query = sql(session)

    assert "products.active IS true" not in query
    assert "products.available IS true" not in query
    assert "products.price_verified IS true" not in query
    assert "products.price >" not in query


def test_restaurant_isolation(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(restaurant_id)

    assert "products.restaurant_id =" in sql(session)
    assert restaurant_id in params(session).values()


def test_list_by_category(repository, session, product, model):
    session.scalars.return_value.all.return_value = [model]

    result = repository.list_by_category(
        product.restaurant_id,
        product.category_id,
    )

    assert result == [product]
    assert product.restaurant_id in params(session).values()
    assert product.category_id in params(session).values()
    assert "products.category_id =" in sql(session)


def test_pagination(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        limit=25,
        offset=50,
    )

    assert 25 in params(session).values()
    assert 50 in params(session).values()
    assert "LIMIT" in sql(session)
    assert "OFFSET" in sql(session)


def test_ordering(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "ORDER BY products.name ASC, products.id ASC" in sql(session)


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


def test_search(repository, session, product, model):
    session.scalars.return_value.all.return_value = [model]

    result = repository.search(
        product.restaurant_id,
        "  hamburguesa  ",
    )

    assert result == [product]
    assert "products.name" in sql(session)
    assert "products.description" in sql(session)
    assert "LIKE" in sql(session)
    assert "hamburguesa" in params(session).values()


def test_search_escapes_wildcards(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.search(uuid4(), "100%_")

    assert "100/%/_" in params(session).values()
    assert "ESCAPE" in sql(session)


@pytest.mark.parametrize("query", ["", "   ", "x" * 151, None, 123])
def test_invalid_search(repository, session, query):
    with pytest.raises(ValidationError):
        repository.search(uuid4(), query)

    session.scalars.assert_not_called()


def test_search_pagination(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.search(
        uuid4(),
        "combo",
        limit=10,
        offset=20,
    )

    assert 10 in params(session).values()
    assert 20 in params(session).values()


def test_get_by_ids(repository, session, product, model):
    session.scalars.return_value.all.return_value = [model]

    result = repository.get_by_ids(
        product.restaurant_id,
        (product.id,),
    )

    assert result == [product]
    assert "products.id IN" in sql(session)
    assert "FOR UPDATE" not in sql(session)


def test_get_by_ids_empty(repository, session):
    assert repository.get_by_ids(uuid4(), ()) == []

    session.scalars.assert_not_called()


def test_get_by_ids_deduplicates(repository, session):
    product_id = uuid4()
    session.scalars.return_value.all.return_value = []

    repository.get_by_ids(
        uuid4(),
        (product_id, product_id),
    )

    assert [product_id] in params(session).values()


def test_get_by_ids_lock(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.get_by_ids(
        uuid4(),
        (uuid4(),),
        for_update=True,
    )

    assert "FOR UPDATE" in sql(session)
    assert "ORDER BY products.id ASC" in sql(session)
    assert statement(session).get_execution_options()["populate_existing"] is True


def test_get_by_ids_includes_unsellable(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.get_by_ids(uuid4(), (uuid4(),))

    assert "products.price_verified IS true" not in sql(session)


def test_count(repository, session):
    session.scalars.return_value.one.return_value = 68

    assert repository.count_by_restaurant(uuid4()) == 68
    assert "count(" in sql(session).lower()
    assert "products.price_verified IS true" in sql(session)


def test_count_all(repository, session):
    session.scalars.return_value.one.return_value = 68

    assert (
        repository.count_by_restaurant(
            uuid4(),
            sellable_only=False,
        )
        == 68
    )

    assert "products.price_verified IS true" not in sql(session)


def test_count_empty(repository, session):
    session.scalars.return_value.one.return_value = 0

    assert repository.count_by_restaurant(uuid4()) == 0


def test_reads_do_not_commit(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error(repository, session, product):
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(product)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
