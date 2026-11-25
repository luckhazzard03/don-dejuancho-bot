import inspect
from uuid import uuid4

import pytest

from app.domain.entities.category import Category
from app.domain.interfaces import (
    BaseRepository,
    CategoryRepository,
    CustomerRepository,
    ModifierRepository,
    ProductRepository,
    RestaurantRepository,
)


@pytest.mark.parametrize(
    "repository",
    [
        BaseRepository,
        CategoryRepository,
        CustomerRepository,
        ModifierRepository,
        ProductRepository,
        RestaurantRepository,
    ],
)
def test_repository_is_abstract(repository):
    assert inspect.isabstract(repository)


@pytest.mark.parametrize(
    "repository",
    [
        BaseRepository,
        CategoryRepository,
        CustomerRepository,
        ModifierRepository,
        ProductRepository,
        RestaurantRepository,
    ],
)
def test_abstract_repository_cannot_be_instantiated(repository):
    with pytest.raises(TypeError):
        repository()


@pytest.mark.parametrize(
    "repository",
    [
        CategoryRepository,
        ProductRepository,
        CustomerRepository,
    ],
)
def test_repository_inherits_base_contract(repository):
    assert issubclass(repository, BaseRepository)


@pytest.mark.parametrize(
    "method",
    ["get_by_id", "add", "update"],
)
def test_base_repository_required_methods(method):
    assert method in BaseRepository.__abstractmethods__


@pytest.mark.parametrize(
    "method",
    [
        "list_by_restaurant",
        "get_by_name",
        "exists_by_name",
    ],
)
def test_category_repository_required_methods(method):
    assert method in CategoryRepository.__abstractmethods__


@pytest.mark.parametrize(
    "method",
    [
        "list_by_restaurant",
        "list_by_category",
        "search",
        "get_by_ids",
        "count_by_restaurant",
    ],
)
def test_product_repository_required_methods(method):
    assert method in ProductRepository.__abstractmethods__


@pytest.mark.parametrize(
    "method",
    [
        "get_by_phone",
        "list_by_restaurant",
        "get_address_by_id",
        "list_addresses",
        "get_default_address",
        "add_address",
        "update_address",
        "clear_default_addresses",
    ],
)
def test_customer_repository_required_methods(method):
    assert method in CustomerRepository.__abstractmethods__


@pytest.mark.parametrize(
    "method",
    [
        "get_group_by_id",
        "get_modifier_by_id",
        "list_groups_by_product",
        "list_modifiers_by_group",
        "get_modifiers_by_ids",
        "add_group",
        "update_group",
        "add_modifier",
        "update_modifier",
        "assign_group_to_product",
        "remove_group_from_product",
    ],
)
def test_modifier_repository_required_methods(method):
    assert method in ModifierRepository.__abstractmethods__


@pytest.mark.parametrize(
    "method",
    ["get_by_id", "get_by_slug", "update"],
)
def test_restaurant_repository_required_methods(method):
    assert method in RestaurantRepository.__abstractmethods__


@pytest.mark.parametrize(
    "repository",
    [
        BaseRepository,
        CategoryRepository,
        CustomerRepository,
        ModifierRepository,
        ProductRepository,
        RestaurantRepository,
    ],
)
def test_repository_does_not_manage_transactions(repository):
    assert not hasattr(repository, "commit")
    assert not hasattr(repository, "rollback")


class InMemoryCategoryRepository(CategoryRepository):
    """Implementacion de prueba sin base de datos."""

    def __init__(self):
        self._categories = {}

    def get_by_id(self, restaurant_id, entity_id):
        return self._categories.get((restaurant_id, entity_id))

    def add(self, entity):
        self._categories[(entity.restaurant_id, entity.id)] = entity

    def update(self, entity):
        self.add(entity)

    def list_by_restaurant(
        self,
        restaurant_id,
        *,
        active_only=True,
        limit=100,
        offset=0,
    ):
        categories = [
            category
            for category in self._categories.values()
            if category.restaurant_id == restaurant_id
            and (category.active or not active_only)
        ]

        categories.sort(
            key=lambda category: (
                category.sort_order,
                category.name,
                str(category.id),
            )
        )

        return categories[offset : offset + limit]

    def get_by_name(self, restaurant_id, name):
        return next(
            (
                category
                for category in self._categories.values()
                if category.restaurant_id == restaurant_id and category.name == name
            ),
            None,
        )

    def exists_by_name(
        self,
        restaurant_id,
        name,
        *,
        exclude_id=None,
    ):
        return any(
            category.restaurant_id == restaurant_id
            and category.name == name
            and category.id != exclude_id
            for category in self._categories.values()
        )


@pytest.fixture
def repository():
    return InMemoryCategoryRepository()


@pytest.fixture
def category():
    return Category(
        id=uuid4(),
        restaurant_id=uuid4(),
        name="Hamburguesas",
    )


def test_concrete_repository_implements_contract(repository):
    assert isinstance(repository, CategoryRepository)
    assert isinstance(repository, BaseRepository)


def test_repository_add_and_get(repository, category):
    repository.add(category)

    assert (
        repository.get_by_id(
            category.restaurant_id,
            category.id,
        )
        == category
    )


def test_repository_missing_entity(repository, category):
    assert (
        repository.get_by_id(
            category.restaurant_id,
            category.id,
        )
        is None
    )


def test_repository_restaurant_isolation(repository, category):
    repository.add(category)

    assert (
        repository.get_by_id(
            uuid4(),
            category.id,
        )
        is None
    )


def test_repository_update(repository, category):
    repository.add(category)

    category.rename("Hamburguesas especiales")
    repository.update(category)

    result = repository.get_by_id(
        category.restaurant_id,
        category.id,
    )

    assert result.name == "Hamburguesas especiales"


def test_repository_search_by_name(repository, category):
    repository.add(category)

    assert (
        repository.get_by_name(
            category.restaurant_id,
            "Hamburguesas",
        )
        == category
    )


def test_repository_duplicate_name(repository, category):
    repository.add(category)

    assert repository.exists_by_name(
        category.restaurant_id,
        category.name,
    )


def test_repository_excludes_current_entity(repository, category):
    repository.add(category)

    assert not repository.exists_by_name(
        category.restaurant_id,
        category.name,
        exclude_id=category.id,
    )


def test_repository_lists_active_categories(repository, category):
    repository.add(category)

    assert repository.list_by_restaurant(
        category.restaurant_id,
    ) == [category]


def test_repository_excludes_inactive_categories(repository, category):
    category.deactivate()
    repository.add(category)

    assert (
        repository.list_by_restaurant(
            category.restaurant_id,
        )
        == []
    )


def test_repository_includes_inactive_categories(repository, category):
    category.deactivate()
    repository.add(category)

    assert repository.list_by_restaurant(
        category.restaurant_id,
        active_only=False,
    ) == [category]


def test_repository_pagination(repository, category):
    repository.add(category)

    second_category = Category(
        id=uuid4(),
        restaurant_id=category.restaurant_id,
        name="Bebidas",
        sort_order=1,
    )

    repository.add(second_category)

    assert repository.list_by_restaurant(
        category.restaurant_id,
        limit=1,
        offset=1,
    ) == [second_category]


def test_repository_list_restaurant_isolation(repository, category):
    repository.add(category)

    assert repository.list_by_restaurant(uuid4()) == []
