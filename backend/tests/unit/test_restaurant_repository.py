from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.restaurant import Restaurant
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.restaurant_repository import RestaurantRepository
from app.domain.value_objects import PhoneNumber
from app.mappers.restaurant_mapper import RestaurantMapper
from app.repositories import SQLAlchemyRestaurantRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def mapper():
    return RestaurantMapper()


@pytest.fixture
def repository(session, mapper):
    return SQLAlchemyRestaurantRepository(session, mapper)


@pytest.fixture
def restaurant():
    return Restaurant(
        id=uuid4(),
        name="Comidas Rapidas Don Dejuancho",
        slug="don-dejuancho",
        phone=PhoneNumber("3001234567"),
        timezone="America/Bogota",
        currency="COP",
        active=True,
    )


@pytest.fixture
def model(restaurant, mapper):
    return mapper.to_model(restaurant)


def compiled(session):
    statement = session.scalars.call_args.args[0]

    return statement.compile(
        dialect=postgresql.dialect(),
    )


def sql(session):
    return str(compiled(session))


def params(session):
    return compiled(session).params


def test_contract(repository):
    assert isinstance(repository, RestaurantRepository)


def test_default_mapper(session):
    repository = SQLAlchemyRestaurantRepository(session)

    assert isinstance(repository._mapper, RestaurantMapper)


def test_get_by_id(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    result = repository.get_by_id(restaurant.id)

    assert result == restaurant


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4()) is None


def test_get_by_id_filter(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_id(restaurant_id)

    assert "restaurants.id =" in sql(session)
    assert restaurant_id in params(session).values()


def test_get_by_slug(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    result = repository.get_by_slug("don-dejuancho")

    assert result == restaurant


def test_get_by_slug_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_slug("inexistente") is None


def test_slug_normalization(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_slug("  DON-DEJUANCHO  ")

    assert "don-dejuancho" in params(session).values()


def test_slug_filter(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_slug("don-dejuancho")

    assert "restaurants.slug =" in sql(session)


@pytest.mark.parametrize(
    "slug",
    ["", "   ", "x" * 101, None, 123, True],
)
def test_invalid_slug(repository, session, slug):
    with pytest.raises(ValidationError):
        repository.get_by_slug(slug)

    session.scalars.assert_not_called()


def test_get_inactive_restaurant(repository, session, restaurant, model):
    restaurant.deactivate()
    model.active = False

    session.scalars.return_value.one_or_none.return_value = model

    result = repository.get_by_id(restaurant.id)

    assert result.active is False
    assert result.can_operate() is False
    assert "restaurants.active IS true" not in sql(session)


def test_update(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    restaurant.name = "Don Dejuancho"
    restaurant.phone = PhoneNumber("3101234567")

    repository.update(restaurant)

    assert model.name == "Don Dejuancho"
    assert model.phone == restaurant.phone.value

    session.flush.assert_called_once()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_update_not_found(repository, session, restaurant):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(restaurant)

    session.flush.assert_not_called()


def test_update_filter(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    repository.update(restaurant)

    assert "restaurants.id =" in sql(session)
    assert restaurant.id in params(session).values()


def test_deactivate(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    restaurant.deactivate()
    repository.update(restaurant)

    assert model.active is False

    session.flush.assert_called_once()


def test_activate(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    model.active = False
    restaurant.activate()

    repository.update(restaurant)

    assert model.active is True


def test_remove_phone(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model

    restaurant.phone = None
    repository.update(restaurant)

    assert model.phone is None


def test_preserve_administrative_fields(repository, session, restaurant, model):
    model.nit = "900123456"
    model.email = "contacto@example.com"
    model.address = "Direccion de prueba"

    session.scalars.return_value.one_or_none.return_value = model

    restaurant.name = "Don Dejuancho"
    repository.update(restaurant)

    assert model.nit == "900123456"
    assert model.email == "contacto@example.com"
    assert model.address == "Direccion de prueba"


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_id(uuid4())
    repository.get_by_slug("don-dejuancho")

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error(repository, session, restaurant, model):
    session.scalars.return_value.one_or_none.return_value = model
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.update(restaurant)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
