from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Session

from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.exceptions import NotFoundError
from app.domain.interfaces.modifier_repository import ModifierRepository
from app.domain.value_objects import Money
from app.mappers.modifier_mapper import ModifierGroupMapper, ModifierMapper
from app.repositories import SQLAlchemyModifierRepository


@pytest.fixture
def session():
    return MagicMock(spec=Session)


@pytest.fixture
def group_mapper():
    return ModifierGroupMapper()


@pytest.fixture
def modifier_mapper():
    return ModifierMapper()


@pytest.fixture
def repository(session, group_mapper, modifier_mapper):
    return SQLAlchemyModifierRepository(
        session,
        group_mapper,
        modifier_mapper,
    )


@pytest.fixture
def group():
    return ModifierGroup(
        id=uuid4(),
        restaurant_id=uuid4(),
        name="Adicionales",
        min_select=0,
        max_select=3,
    )


@pytest.fixture
def modifier(group):
    return Modifier(
        id=uuid4(),
        restaurant_id=group.restaurant_id,
        group_id=group.id,
        name="Queso",
        extra_price=Money("2000"),
    )


@pytest.fixture
def group_model(group, group_mapper):
    return group_mapper.to_model(group)


@pytest.fixture
def modifier_model(modifier, modifier_mapper):
    return modifier_mapper.to_model(modifier)


def compiled(session, method="scalars"):
    statement = getattr(session, method).call_args.args[0]
    return statement.compile(dialect=postgresql.dialect())


def sql(session, method="scalars"):
    return str(compiled(session, method))


def params(session, method="scalars"):
    return compiled(session, method).params


def test_contract(repository):
    assert isinstance(repository, ModifierRepository)


def test_default_mappers(session):
    repository = SQLAlchemyModifierRepository(session)

    assert isinstance(repository._group_mapper, ModifierGroupMapper)
    assert isinstance(repository._modifier_mapper, ModifierMapper)


def test_get_group(repository, session, group, group_model):
    session.scalars.return_value.one_or_none.return_value = group_model

    assert (
        repository.get_group_by_id(
            group.restaurant_id,
            group.id,
        )
        == group
    )

    assert group.restaurant_id in params(session).values()
    assert group.id in params(session).values()


def test_get_group_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_group_by_id(uuid4(), uuid4()) is None


def test_get_modifier(repository, session, modifier, modifier_model):
    session.scalars.return_value.one_or_none.return_value = modifier_model

    assert (
        repository.get_modifier_by_id(
            modifier.restaurant_id,
            modifier.id,
        )
        == modifier
    )

    assert modifier.restaurant_id in params(session).values()
    assert modifier.id in params(session).values()


def test_get_modifier_not_found(repository, session):
    session.scalars.return_value.one_or_none.return_value = None

    assert repository.get_modifier_by_id(uuid4(), uuid4()) is None


def test_list_groups(repository, session, group, group_model):
    product_id = uuid4()
    session.scalars.return_value.all.return_value = [group_model]

    assert repository.list_groups_by_product(
        group.restaurant_id,
        product_id,
    ) == [group]

    assert product_id in params(session).values()
    assert group.restaurant_id in params(session).values()


def test_group_join(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_groups_by_product(uuid4(), uuid4())

    query = sql(session)

    assert "JOIN product_modifier_groups" in query
    assert (
        "product_modifier_groups.restaurant_id = modifier_groups.restaurant_id"
    ) in query
    assert ("product_modifier_groups.group_id = modifier_groups.id") in query


def test_active_groups(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_groups_by_product(uuid4(), uuid4())

    assert "modifier_groups.active IS true" in sql(session)


def test_all_groups(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_groups_by_product(
        uuid4(),
        uuid4(),
        active_only=False,
    )

    assert "modifier_groups.active IS true" not in sql(session)


def test_empty_groups(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_groups_by_product(uuid4(), uuid4()) == []


def test_group_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_groups_by_product(uuid4(), uuid4())

    assert "ORDER BY modifier_groups.name ASC, modifier_groups.id ASC" in sql(session)


def test_list_modifiers(repository, session, modifier, modifier_model):
    session.scalars.return_value.all.return_value = [modifier_model]

    assert repository.list_modifiers_by_group(
        modifier.restaurant_id,
        modifier.group_id,
    ) == [modifier]

    assert modifier.restaurant_id in params(session).values()
    assert modifier.group_id in params(session).values()


def test_selectable_modifiers(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_modifiers_by_group(uuid4(), uuid4())

    query = sql(session)

    assert "modifiers.active IS true" in query
    assert "modifiers.available IS true" in query
    assert "modifier_groups.active IS true" in query
    assert "JOIN modifier_groups" in query


def test_all_modifiers(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_modifiers_by_group(
        uuid4(),
        uuid4(),
        selectable_only=False,
    )

    query = sql(session)

    assert "modifiers.active IS true" not in query
    assert "modifiers.available IS true" not in query
    assert "JOIN modifier_groups" not in query


def test_empty_modifiers(repository, session):
    session.scalars.return_value.all.return_value = []

    assert repository.list_modifiers_by_group(uuid4(), uuid4()) == []


def test_modifier_order(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_modifiers_by_group(uuid4(), uuid4())

    assert "ORDER BY modifiers.name ASC, modifiers.id ASC" in sql(session)


def test_get_modifiers_by_ids(repository, session, modifier, modifier_model):
    session.scalars.return_value.all.return_value = [modifier_model]

    assert repository.get_modifiers_by_ids(
        modifier.restaurant_id,
        (modifier.id,),
    ) == [modifier]

    assert "modifiers.id IN" in sql(session)
    assert "FOR UPDATE" not in sql(session)


def test_empty_ids(repository, session):
    assert repository.get_modifiers_by_ids(uuid4(), ()) == []

    session.scalars.assert_not_called()


def test_duplicate_ids(repository, session):
    modifier_id = uuid4()
    session.scalars.return_value.all.return_value = []

    repository.get_modifiers_by_ids(
        uuid4(),
        (modifier_id, modifier_id),
    )

    assert [modifier_id] in params(session).values()


def test_lock_modifiers(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.get_modifiers_by_ids(
        uuid4(),
        (uuid4(),),
        for_update=True,
    )

    statement = session.scalars.call_args.args[0]

    assert "FOR UPDATE" in sql(session)
    assert "ORDER BY modifiers.id ASC" in sql(session)
    assert statement.get_execution_options()["populate_existing"] is True


def test_add_group(repository, session, group):
    repository.add_group(group)

    model = session.add.call_args.args[0]

    assert model.id == group.id
    assert model.name == group.name

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_group(repository, session, group, group_model):
    session.scalars.return_value.one_or_none.return_value = group_model

    group.change_limits(1, 5)
    repository.update_group(group)

    assert group_model.min_select == 1
    assert group_model.max_select == 5

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_group_not_found(repository, session, group):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update_group(group)

    session.flush.assert_not_called()


def test_add_modifier(repository, session, modifier):
    repository.add_modifier(modifier)

    model = session.add.call_args.args[0]

    assert model.id == modifier.id
    assert model.extra_price == modifier.extra_price.amount

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_modifier(repository, session, modifier, modifier_model):
    session.scalars.return_value.one_or_none.return_value = modifier_model

    modifier.change_price(Money("3500"))
    modifier.mark_unavailable()

    repository.update_modifier(modifier)

    assert modifier_model.extra_price == modifier.extra_price.amount
    assert modifier_model.available is False

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_update_modifier_not_found(repository, session, modifier):
    session.scalars.return_value.one_or_none.return_value = None

    with pytest.raises(NotFoundError):
        repository.update_modifier(modifier)

    session.flush.assert_not_called()


def test_assign_group(repository, session):
    restaurant_id, product_id, group_id = uuid4(), uuid4(), uuid4()

    repository.assign_group_to_product(
        restaurant_id,
        product_id,
        group_id,
    )

    query = sql(session, "execute")
    values = params(session, "execute")

    assert "INSERT INTO product_modifier_groups" in query
    assert values["restaurant_id"] == restaurant_id
    assert values["product_id"] == product_id
    assert values["group_id"] == group_id

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_assignment_conflict_clause(repository, session):
    repository.assign_group_to_product(uuid4(), uuid4(), uuid4())

    query = sql(session, "execute")

    assert ("ON CONFLICT ON CONSTRAINT uq_product_modifier_group DO NOTHING") in query


def test_remove_group(repository, session):
    restaurant_id, product_id, group_id = uuid4(), uuid4(), uuid4()

    repository.remove_group_from_product(
        restaurant_id,
        product_id,
        group_id,
    )

    query = sql(session, "execute")
    values = params(session, "execute").values()

    assert "DELETE FROM product_modifier_groups" in query
    assert "product_modifier_groups.restaurant_id =" in query
    assert "product_modifier_groups.product_id =" in query
    assert "product_modifier_groups.group_id =" in query

    assert restaurant_id in values
    assert product_id in values
    assert group_id in values

    session.flush.assert_called_once()
    session.commit.assert_not_called()


def test_reads_do_not_modify_transaction(repository, session):
    session.scalars.return_value.all.return_value = []

    repository.list_groups_by_product(uuid4(), uuid4())
    repository.list_modifiers_by_group(uuid4(), uuid4())

    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_flush_error(repository, session, modifier):
    session.flush.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.add_modifier(modifier)

    session.commit.assert_not_called()
    session.rollback.assert_not_called()


def test_assignment_error(repository, session):
    session.execute.side_effect = RuntimeError("Database error")

    with pytest.raises(RuntimeError, match="Database error"):
        repository.assign_group_to_product(uuid4(), uuid4(), uuid4())

    session.flush.assert_not_called()
    session.commit.assert_not_called()
    session.rollback.assert_not_called()
