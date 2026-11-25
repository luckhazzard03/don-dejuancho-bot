from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.customer_repository import CustomerRepository
from app.domain.value_objects import Address, PhoneNumber
from app.mappers.customer_mapper import CustomerAddressMapper, CustomerMapper
from app.repositories import SQLAlchemyCustomerRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def customer_mapper():
    return CustomerMapper()


@pytest.fixture
def address_mapper():
    return CustomerAddressMapper()


@pytest.fixture
def repository(session, customer_mapper, address_mapper):
    return SQLAlchemyCustomerRepository(
        session,
        customer_mapper,
        address_mapper,
    )


@pytest.fixture
def customer():
    return Customer(
        id=uuid4(),
        restaurant_id=uuid4(),
        phone=PhoneNumber("3001234567"),
        full_name="Cliente de prueba",
        email="cliente@example.com",
    )


@pytest.fixture
def address(customer):
    return CustomerAddress(
        id=uuid4(),
        restaurant_id=customer.restaurant_id,
        customer_id=customer.id,
        address=Address(
            address="Calle 10 # 20-30",
            neighborhood="Barrio de prueba",
            city="Bogota",
            instructions="Tocar el timbre",
        ),
        label="Casa",
        is_default=True,
    )


@pytest.fixture
def customer_model(customer, customer_mapper):
    return customer_mapper.to_model(customer)


@pytest.fixture
def address_model(address, address_mapper):
    return address_mapper.to_model(address)


def compiled(session, method="scalars"):
    statement = getattr(session, method).call_args.args[0]
    return statement.compile(dialect=postgresql.dialect())


def sql(session, method="scalars"):
    return str(compiled(session, method))


def params(session, method="scalars"):
    return compiled(session, method).params


def test_contract(repository):
    assert isinstance(repository, CustomerRepository)


def test_default_mappers(session):
    repository = SQLAlchemyCustomerRepository(session)

    assert isinstance(repository._customer_mapper, CustomerMapper)
    assert isinstance(repository._address_mapper, CustomerAddressMapper)


def test_get_by_id(repository, session, customer, customer_model):
    session.scalars.return_value.one_or_none.return_value = customer_model

    assert (
        repository.get_by_id(
            customer.restaurant_id,
            customer.id,
        )
        == customer
    )

    assert customer.restaurant_id in params(session).values()
    assert customer.id in params(session).values()


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4(), uuid4()) is None


def test_get_by_phone(repository, session, customer, customer_model):
    session.scalars.return_value.one_or_none.return_value = customer_model

    assert (
        repository.get_by_phone(
            customer.restaurant_id,
            customer.phone,
        )
        == customer
    )

    assert customer.phone.value in params(session).values()
    assert customer.restaurant_id in params(session).values()
    assert "customers.phone =" in sql(session)


def test_phone_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert (
        repository.get_by_phone(
            uuid4(),
            PhoneNumber("3001234567"),
        )
        is None
    )


def test_invalid_phone(repository, session):
    with pytest.raises(ValidationError):
        repository.get_by_phone(uuid4(), "3001234567")

    session.scalars.assert_not_called()


def test_add_customer(repository, session, customer):
    repository.add(customer)

    model = session.add.call_args.args[0]

    assert model.id == customer.id
    assert model.phone == customer.phone.value

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_add_customer_without_name(repository, session, customer):
    customer.full_name = None
    customer.email = None

    repository.add(customer)

    model = session.add.call_args.args[0]

    assert model.full_name is None
    assert model.email is None


def test_update_customer(repository, session, customer, customer_model):
    session.scalars.return_value.one_or_none.return_value = customer_model

    customer.change_name("Cliente actualizado")
    customer.change_email("nuevo@example.com")

    repository.update(customer)

    assert customer_model.full_name == customer.full_name
    assert customer_model.email == customer.email

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_customer_not_found(repository, session, customer):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(customer)

    session.flush.assert_not_called()


def test_deactivate_customer(repository, session, customer, customer_model):
    session.scalars.return_value.one_or_none.return_value = customer_model

    customer.deactivate()
    repository.update(customer)

    assert customer_model.active is False


def test_list_customers(repository, session, customer, customer_model):
    session.scalars.return_value.all.return_value = [customer_model]

    assert repository.list_by_restaurant(
        customer.restaurant_id,
    ) == [customer]


def test_empty_customers(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_by_restaurant(uuid4()) == []


def test_active_customers(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "customers.active IS true" in sql(session)


def test_all_customers(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        active_only=False,
    )

    assert "customers.active IS true" not in sql(session)


def test_restaurant_filter(repository, session):
    restaurant_id = uuid4()
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(restaurant_id)

    assert "customers.restaurant_id =" in sql(session)
    assert restaurant_id in params(session).values()


def test_customer_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "ORDER BY customers.full_name ASC NULLS LAST, customers.id ASC" in sql(
        session
    )


def test_pagination(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        limit=25,
        offset=50,
    )

    assert 25 in params(session).values()
    assert 50 in params(session).values()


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


def test_get_address(repository, session, address, address_model):
    session.scalars.return_value.one_or_none.return_value = address_model

    assert (
        repository.get_address_by_id(
            address.restaurant_id,
            address.customer_id,
            address.id,
        )
        == address
    )


def test_address_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_address_by_id(uuid4(), uuid4(), uuid4()) is None


def test_address_ownership_filters(repository, session):
    restaurant_id, customer_id, address_id = uuid4(), uuid4(), uuid4()

    session.scalars.return_value.one_or_none.return_value = None

    repository.get_address_by_id(
        restaurant_id,
        customer_id,
        address_id,
    )

    query = sql(session)
    values = params(session).values()

    assert "customer_addresses.restaurant_id =" in query
    assert "customer_addresses.customer_id =" in query
    assert "customer_addresses.id =" in query

    assert restaurant_id in values
    assert customer_id in values
    assert address_id in values


def test_list_addresses(repository, session, address, address_model):
    session.scalars.return_value.all.return_value = [address_model]

    assert repository.list_addresses(
        address.restaurant_id,
        address.customer_id,
    ) == [address]


def test_empty_addresses(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_addresses(uuid4(), uuid4()) == []


def test_active_addresses(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_addresses(uuid4(), uuid4())

    assert "customer_addresses.active IS true" in sql(session)


def test_all_addresses(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_addresses(
        uuid4(),
        uuid4(),
        active_only=False,
    )

    assert "customer_addresses.active IS true" not in sql(session)


def test_address_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_addresses(uuid4(), uuid4())

    assert "ORDER BY customer_addresses.is_default DESC" in sql(session)
    assert "customer_addresses.label ASC NULLS LAST" in sql(session)


def test_list_address_ownership(repository, session):
    restaurant_id, customer_id = uuid4(), uuid4()

    session.scalars.return_value.all.return_value = []

    repository.list_addresses(restaurant_id, customer_id)

    assert restaurant_id in params(session).values()
    assert customer_id in params(session).values()


def test_default_address(repository, session, address, address_model):
    session.scalars.return_value.one_or_none.return_value = address_model

    assert (
        repository.get_default_address(
            address.restaurant_id,
            address.customer_id,
        )
        == address
    )


def test_default_address_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_default_address(uuid4(), uuid4()) is None


def test_default_address_filters(repository, session):
    restaurant_id, customer_id = uuid4(), uuid4()

    session.scalars.return_value.one_or_none.return_value = None

    repository.get_default_address(restaurant_id, customer_id)

    query = sql(session)

    assert "customer_addresses.is_default IS true" in query
    assert "customer_addresses.active IS true" in query
    assert restaurant_id in params(session).values()
    assert customer_id in params(session).values()


def test_add_address(repository, session, address):
    repository.add_address(address)

    model = session.add.call_args.args[0]

    assert model.id == address.id
    assert model.customer_id == address.customer_id
    assert model.restaurant_id == address.restaurant_id
    assert model.address == address.address.address
    assert model.is_default is True

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_address(repository, session, address, address_model):
    session.scalars.return_value.one_or_none.return_value = address_model

    address.change_label("Trabajo")
    address.change_address(
        Address(
            address="Carrera 20 # 30-40",
            neighborhood="Barrio nuevo",
        )
    )

    repository.update_address(address)

    assert address_model.label == "Trabajo"
    assert address_model.address == address.address.address

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_address_not_found(repository, session, address):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update_address(address)

    session.flush.assert_not_called()


def test_deactivate_address(repository, session, address, address_model):
    session.scalars.return_value.one_or_none.return_value = address_model

    address.deactivate()
    repository.update_address(address)

    assert address_model.active is False
    assert address_model.is_default is False


def test_clear_default_addresses(repository, session):
    restaurant_id, customer_id = uuid4(), uuid4()

    repository.clear_default_addresses(
        restaurant_id,
        customer_id,
    )

    query = sql(session, "execute")
    values = params(session, "execute")

    assert "UPDATE customer_addresses" in query
    assert "customer_addresses.restaurant_id =" in query
    assert "customer_addresses.customer_id =" in query
    assert "customer_addresses.is_default IS true" in query

    assert values["is_default"] is False
    assert restaurant_id in values.values()
    assert customer_id in values.values()

    assert session.flush.call_count == 2
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_clear_defaults_synchronizes_session(repository, session):
    repository.clear_default_addresses(uuid4(), uuid4())

    statement = session.execute.call_args.args[0]

    assert statement.get_execution_options()["synchronize_session"] == "fetch"


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.one_or_none.return_value = None
    session.scalars.return_value.all.return_value = []

    repository.get_by_id(uuid4(), uuid4())
    repository.list_addresses(uuid4(), uuid4())
    repository.get_default_address(uuid4(), uuid4())

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error(repository, session, customer):
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(customer)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_clear_defaults_error(repository, session):
    session.execute.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.clear_default_addresses(uuid4(), uuid4())

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
