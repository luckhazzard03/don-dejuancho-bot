from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.domain.entities.product import Product
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.product_repository import ProductRepository
from app.mappers.product_mapper import ProductMapper
from app.models.product import Product as ProductModel


class SQLAlchemyProductRepository(ProductRepository):
    """Repositorio SQLAlchemy para productos del catalogo."""

    def __init__(
        self,
        session: Session,
        mapper: ProductMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper if mapper is not None else ProductMapper()

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "El limite debe estar entre 1 y 500.",
                field="limit",
            )

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValidationError(
                "El desplazamiento debe ser mayor o igual a cero.",
                field="offset",
            )

    @staticmethod
    def _sellable_conditions():
        return (
            ProductModel.active.is_(True),
            ProductModel.available.is_(True),
            ProductModel.price_verified.is_(True),
            ProductModel.price > 0,
        )

    def _base_statement(
        self,
        restaurant_id: UUID,
        sellable_only: bool = False,
    ):
        statement = select(ProductModel).where(
            ProductModel.restaurant_id == restaurant_id,
        )

        if sellable_only:
            statement = statement.where(
                *self._sellable_conditions(),
            )

        return statement

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> ProductModel | None:
        statement = self._base_statement(restaurant_id).where(
            ProductModel.id == entity_id,
        )

        return self._session.scalars(statement).one_or_none()

    def _list_products(
        self,
        statement,
        limit: int,
        offset: int,
    ) -> list[Product]:
        self._validate_pagination(limit, offset)

        statement = (
            statement.order_by(
                ProductModel.name.asc(),
                ProductModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        models = self._session.scalars(statement).all()

        return [self._mapper.to_domain(model) for model in models]

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Product | None:
        model = self._get_model(restaurant_id, entity_id)

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def add(self, entity: Product) -> None:
        self._session.add(
            self._mapper.to_model(entity),
        )
        self._session.flush()

    def update(self, entity: Product) -> None:
        model = self._get_model(
            entity.restaurant_id,
            entity.id,
        )

        if model is None:
            raise NotFoundError("Producto", entity.id)

        self._mapper.update_model(entity, model)
        self._session.flush()

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        sellable_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        statement = self._base_statement(
            restaurant_id,
            sellable_only,
        )

        return self._list_products(statement, limit, offset)

    def list_by_category(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        *,
        sellable_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        statement = self._base_statement(
            restaurant_id,
            sellable_only,
        ).where(
            ProductModel.category_id == category_id,
        )

        return self._list_products(statement, limit, offset)

    def search(
        self,
        restaurant_id: UUID,
        query: str,
        *,
        sellable_only: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Product]:
        if not isinstance(query, str):
            raise ValidationError(
                "La busqueda debe ser texto.",
                field="query",
            )

        query = query.strip()

        if not query or len(query) > 150:
            raise ValidationError(
                "La busqueda debe contener entre 1 y 150 caracteres.",
                field="query",
            )

        statement = self._base_statement(
            restaurant_id,
            sellable_only,
        ).where(
            or_(
                ProductModel.name.icontains(
                    query,
                    autoescape=True,
                ),
                ProductModel.description.icontains(
                    query,
                    autoescape=True,
                ),
            ),
        )

        return self._list_products(statement, limit, offset)

    def get_by_ids(
        self,
        restaurant_id: UUID,
        product_ids: tuple[UUID, ...],
        *,
        for_update: bool = False,
    ) -> list[Product]:
        if not product_ids:
            return []

        unique_ids = tuple(dict.fromkeys(product_ids))

        statement = (
            self._base_statement(restaurant_id)
            .where(ProductModel.id.in_(unique_ids))
            .order_by(ProductModel.id.asc())
        )

        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True,
            )

        models = self._session.scalars(statement).all()

        return [self._mapper.to_domain(model) for model in models]

    def count_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        sellable_only: bool = True,
    ) -> int:
        statement = (
            select(func.count())
            .select_from(ProductModel)
            .where(
                ProductModel.restaurant_id == restaurant_id,
            )
        )

        if sellable_only:
            statement = statement.where(
                *self._sellable_conditions(),
            )

        return self._session.scalars(statement).one()
