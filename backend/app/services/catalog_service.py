from uuid import UUID, uuid4

from app.domain.entities.category import Category
from app.domain.entities.product import Product
from app.domain.exceptions import ConflictError
from app.domain.exceptions.not_found import NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Money


class CatalogService:
    """Gestion del catalogo comercial."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def _ensure_restaurant(self, restaurant_id: UUID) -> None:
        restaurant = self._uow.restaurants.get_by_id(restaurant_id)

        if restaurant is None:
            raise NotFoundError("Restaurante", restaurant_id)

        restaurant.ensure_active()

    def list_categories(
        self, restaurant_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> list[Category]:
        with self._uow:
            result = self.list_categories_in_transaction(
                restaurant_id, limit=limit, offset=offset
            )
            return result

    def list_categories_in_transaction(
        self, restaurant_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> list[Category]:
        self._ensure_restaurant(restaurant_id)
        return self._uow.categories.list_by_restaurant(
            restaurant_id, active_only=True, limit=limit, offset=offset
        )

    def list_products(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        with self._uow:
            result = self.list_products_in_transaction(
                restaurant_id, category_id, limit=limit, offset=offset
            )
            return result

    def list_products_in_transaction(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        self._ensure_restaurant(restaurant_id)
        category = self._uow.categories.get_by_id(restaurant_id, category_id)
        if category is None or not category.active:
            raise NotFoundError("Categoria", category_id)
        return self._uow.products.list_by_category(
            restaurant_id, category_id, sellable_only=True, limit=limit, offset=offset
        )

    def get_product(self, restaurant_id: UUID, product_id: UUID) -> Product:
        with self._uow:
            result = self.get_product_in_transaction(restaurant_id, product_id)
            return result

    def get_product_in_transaction(
        self, restaurant_id: UUID, product_id: UUID
    ) -> Product:
        self._ensure_restaurant(restaurant_id)
        product = self._uow.products.get_by_id(restaurant_id, product_id)
        if product is None:
            raise NotFoundError("Producto", product_id)
        product.ensure_sellable()
        category = self._uow.categories.get_by_id(restaurant_id, product.category_id)
        if category is None or not category.active:
            raise NotFoundError("Categoria", product.category_id)
        return product

    def search_products(
        self,
        restaurant_id: UUID,
        query: str,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Product]:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            products = self._uow.products.search(
                restaurant_id,
                query,
                sellable_only=True,
                limit=limit,
                offset=offset,
            )

            categories = {}

            for product in products:
                category_id = product.category_id

                if category_id not in categories:
                    categories[category_id] = self._uow.categories.get_by_id(
                        restaurant_id,
                        category_id,
                    )

            return [
                product
                for product in products
                if categories[product.category_id] is not None
                and categories[product.category_id].active
            ]

    def create_category(
        self,
        restaurant_id: UUID,
        name: str,
        *,
        description: str | None = None,
        sort_order: int = 0,
    ) -> Category:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            category = Category(
                id=uuid4(),
                restaurant_id=restaurant_id,
                name=name,
                description=description,
                sort_order=sort_order,
            )

            if self._uow.categories.exists_by_name(
                restaurant_id,
                category.name,
            ):
                raise ConflictError(
                    "La categoria ya existe.",
                    code="CATEGORY_ALREADY_EXISTS",
                )

            self._uow.categories.add(category)
            self._uow.commit()

            return category

    def create_product(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        name: str,
        price: Money,
        *,
        description: str | None = None,
        image_url: str | None = None,
    ) -> Product:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            category = self._uow.categories.get_by_id(
                restaurant_id,
                category_id,
            )

            if category is None or not category.active:
                raise NotFoundError("Categoria", category_id)

            product = Product(
                id=uuid4(),
                restaurant_id=restaurant_id,
                category_id=category_id,
                name=name,
                price=price,
                description=description,
                image_url=image_url,
                price_verified=False,
            )

            self._uow.products.add(product)
            self._uow.commit()

            return product

    def change_product_price(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        price: Money,
    ) -> Product:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            product = self._uow.products.get_by_id(
                restaurant_id,
                product_id,
            )

            if product is None:
                raise NotFoundError("Producto", product_id)

            product.change_price(price)

            self._uow.products.update(product)
            self._uow.commit()

            return product

    def verify_product_price(
        self,
        restaurant_id: UUID,
        product_id: UUID,
    ) -> Product:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            product = self._uow.products.get_by_id(
                restaurant_id,
                product_id,
            )

            if product is None:
                raise NotFoundError("Producto", product_id)

            product.verify_price()

            self._uow.products.update(product)
            self._uow.commit()

            return product

    def set_product_availability(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        available: bool,
    ) -> Product:
        with self._uow:
            self._ensure_restaurant(restaurant_id)

            product = self._uow.products.get_by_id(
                restaurant_id,
                product_id,
            )

            if product is None:
                raise NotFoundError("Producto", product_id)

            if available:
                product.mark_available()
            else:
                product.mark_unavailable()

            self._uow.products.update(product)
            self._uow.commit()

            return product
