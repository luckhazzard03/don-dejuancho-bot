from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.user_repository import UserRepository
from app.domain.value_objects import PhoneNumber
from app.mappers.user_mapper import UserMapper
from app.models.role import Role
from app.repositories import SQLAlchemyUserRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def repository(session):
    return SQLAlchemyUserRepository(session)


@pytest.fixture
def role():
    return Role(
        id=17,
        code="admin",
        name="Administrador",
        active=True,
    )


@pytest.fixture
def user():
    return User(
        id=uuid4(),
        restaurant_id=uuid4(),
        role=UserRole.ADMIN,
        full_name="Administrador de prueba",
        email="admin@example.com",
        password_hash="test-hash",
        phone=PhoneNumber("3001234567"),
        active=True,
        whatsapp_authorized=True,
    )


@pytest.fixture
def model(user, role):
    return UserMapper(
        {role.id: UserRole.ADMIN},
    ).to_model(user)


def compiled(session, index=0):
    statement = session.scalars.call_args_list[index].args[0]
    return statement.compile(dialect=postgresql.dialect())


def sql(session, index=0):
    return str(compiled(session, index))


def params(session, index=0):
    return compiled(session, index).params


def test_contract(repository):
    assert isinstance(repository, UserRepository)


def test_load_roles(repository, session, role):
    session.scalars.return_value.all.return_value = [role]

    assert repository._load_roles() == {
        17: UserRole.ADMIN,
    }


def test_unknown_role(repository, session, role):
    role.code = "unknown"

    session.scalars.return_value.all.return_value = [role]

    with pytest.raises(ValidationError):
        repository._load_roles()


def test_get_active_role(repository, session):
    session.scalars.return_value.one_or_none.return_value = 17

    assert repository._get_active_role_id(UserRole.ADMIN) == 17
    assert "roles.active IS true" in sql(session)
    assert "admin" in params(session).values()


def test_missing_active_role(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(ValidationError):
        repository._get_active_role_id(UserRole.ADMIN)


def test_invalid_active_role(repository, session):
    with pytest.raises(ValidationError):
        repository._get_active_role_id("invalid")

    session.scalars.assert_not_called()


def test_get_by_id(repository, session, user, model, role):
    session.scalars.return_value.one_or_none.return_value = model
    session.scalars.return_value.all.return_value = [role]

    assert (
        repository.get_by_id(
            user.restaurant_id,
            user.id,
        )
        == user
    )

    assert user.restaurant_id in params(session).values()
    assert user.id in params(session).values()


def test_get_by_id_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_by_id(uuid4(), uuid4()) is None
    assert session.scalars.call_count == 1


def test_get_by_email(repository, session, user, model, role):
    session.scalars.return_value.one_or_none.return_value = model
    session.scalars.return_value.all.return_value = [role]

    result = repository.get_by_email(
        user.restaurant_id,
        "  ADMIN@EXAMPLE.COM  ",
    )

    assert result == user
    assert "admin@example.com" in params(session).values()
    assert user.restaurant_id in params(session).values()


def test_email_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert (
        repository.get_by_email(
            uuid4(),
            "unknown@example.com",
        )
        is None
    )


@pytest.mark.parametrize(
    "email",
    ["", "   ", "x" * 151, None, 123, True],
)
def test_invalid_email(repository, session, email):
    with pytest.raises(ValidationError):
        repository.get_by_email(uuid4(), email)

    session.scalars.assert_not_called()


def test_get_by_phone(repository, session, user, model, role):
    session.scalars.return_value.one_or_none.return_value = model
    session.scalars.return_value.all.return_value = [role]

    assert (
        repository.get_by_phone(
            user.restaurant_id,
            user.phone,
        )
        == user
    )

    assert user.phone.value in params(session).values()
    assert user.restaurant_id in params(session).values()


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


def test_get_for_update(repository, session, user, model, role):
    session.scalars.return_value.one_or_none.return_value = model
    session.scalars.return_value.all.return_value = [role]

    assert (
        repository.get_for_update(
            user.restaurant_id,
            user.id,
        )
        == user
    )

    statement = session.scalars.call_args_list[0].args[0]

    assert "FOR UPDATE" in sql(session)
    assert statement.get_execution_options()["populate_existing"] is True


def test_lock_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_for_update(uuid4(), uuid4()) is None


def test_add(repository, session, user):
    session.scalars.return_value.one_or_none.return_value = 17

    repository.add(user)

    model = session.add.call_args.args[0]

    assert model.id == user.id
    assert model.restaurant_id == user.restaurant_id
    assert model.role_id == 17
    assert model.password_hash == user.password_hash

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_add_normalizes_email(repository, session, user):
    session.scalars.return_value.one_or_none.return_value = 17
    user.email = " ADMIN@EXAMPLE.COM "

    repository.add(user)

    model = session.add.call_args.args[0]

    assert model.email == "admin@example.com"


def test_add_inactive_role(repository, session, user):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(ValidationError):
        repository.add(user)

    session.add.assert_not_called()
    session.flush.assert_not_called()


def test_update(repository, session, user, model):
    session.scalars.return_value.one_or_none.side_effect = [
        model,
        29,
    ]

    user.role = UserRole.KITCHEN
    user.full_name = "Empleado actualizado"

    repository.update(user)

    assert model.role_id == 29
    assert model.full_name == user.full_name

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_not_found(repository, session, user):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update(user)

    session.flush.assert_not_called()


def test_update_inactive_role(repository, session, user, model):
    session.scalars.return_value.one_or_none.side_effect = [
        model,
        None,
    ]

    with pytest.raises(ValidationError):
        repository.update(user)

    session.flush.assert_not_called()


def test_deactivate_user(repository, session, user, model):
    session.scalars.return_value.one_or_none.side_effect = [
        model,
        17,
    ]

    user.deactivate()

    repository.update(user)

    assert model.active is False
    assert model.whatsapp_authorized is False


def test_revoke_whatsapp(repository, session, user, model):
    session.scalars.return_value.one_or_none.side_effect = [
        model,
        17,
    ]

    user.revoke_whatsapp()

    repository.update(user)

    assert model.active is True
    assert model.whatsapp_authorized is False


def test_list_users(repository, session, user, model, role):
    session.scalars.return_value.all.side_effect = [
        [model],
        [role],
    ]

    assert repository.list_by_restaurant(
        user.restaurant_id,
    ) == [user]

    assert session.scalars.call_count == 2


def test_empty_users(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_by_restaurant(uuid4()) == []
    assert session.scalars.call_count == 1


def test_active_filter(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "users.active IS true" in sql(session)


def test_include_inactive(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        active_only=False,
    )

    assert "users.active IS true" not in sql(session)


def test_role_filter(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        role=UserRole.KITCHEN,
    )

    assert "JOIN roles" in sql(session)
    assert "roles.code =" in sql(session)
    assert "kitchen" in params(session).values()


def test_invalid_role_filter(repository, session):
    with pytest.raises(ValidationError):
        repository.list_by_restaurant(
            uuid4(),
            role="invalid",
        )

    session.scalars.assert_not_called()


def test_restaurant_filter(repository, session):
    restaurant_id = uuid4()

    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(restaurant_id)

    assert "users.restaurant_id =" in sql(session)
    assert restaurant_id in params(session).values()


def test_pagination(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(
        uuid4(),
        limit=25,
        offset=50,
    )

    assert 25 in params(session).values()
    assert 50 in params(session).values()


def test_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_by_restaurant(uuid4())

    assert "ORDER BY users.full_name ASC, users.id ASC" in sql(session)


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


def test_count_active_by_role(repository, session):
    restaurant_id = uuid4()

    session.scalars.return_value.one.return_value = 3

    assert (
        repository.count_active_by_role(
            restaurant_id,
            UserRole.ADMIN,
        )
        == 3
    )

    assert "users.active IS true" in sql(session)
    assert "JOIN roles" in sql(session)
    assert restaurant_id in params(session).values()
    assert "admin" in params(session).values()


def test_count_empty(repository, session):
    session.scalars.return_value.one.return_value = 0

    assert (
        repository.count_active_by_role(
            uuid4(),
            UserRole.OWNER,
        )
        == 0
    )


def test_count_invalid_role(repository, session):
    with pytest.raises(ValidationError):
        repository.count_active_by_role(
            uuid4(),
            "invalid",
        )

    session.scalars.assert_not_called()


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    repository.get_by_id(uuid4(), uuid4())
    repository.get_by_email(uuid4(), "admin@example.com")

    session.add.assert_not_called()
    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error(repository, session, user):
    session.scalars.return_value.one_or_none.return_value = 17
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add(user)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()
