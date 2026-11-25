from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.category import Category
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.category_repository import CategoryRepository
from app.mappers.category_mapper import CategoryMapper
from app.models.category import Category as CategoryModel


class SQLAlchemyCategoryRepository(CategoryRepository):
    """Repositorio SQLAlchemy para categorias del catalogo."""

    def __init__(
        self,
        session: Session,
        mapper: CategoryMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper if mapper is not None else CategoryMapper()

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> CategoryModel | None:
        statement = select(CategoryModel).where(
            CategoryModel.restaurant_id == restaurant_id,
            CategoryModel.id == entity_id,
        )

        return self._session.scalars(statement).one_or_none()

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Category | None:
        model = self._get_model(restaurant_id, entity_id)

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def add(self, entity: Category) -> None:
        model = self._mapper.to_model(entity)
        self._session.add(model)
        self._session.flush()

    def update(self, entity: Category) -> None:
        model = self._get_model(
            entity.restaurant_id,
            entity.id,
        )

        if model is None:
            raise NotFoundError("Categoria", entity.id)

        self._mapper.update_model(entity, model)
        self._session.flush()

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Category]:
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

        statement = select(CategoryModel).where(
            CategoryModel.restaurant_id == restaurant_id,
        )

        if active_only:
            statement = statement.where(
                CategoryModel.active.is_(True),
            )

        statement = (
            statement.order_by(
                CategoryModel.sort_order.asc(),
                CategoryModel.name.asc(),
                CategoryModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        models = self._session.scalars(statement).all()

        return [self._mapper.to_domain(model) for model in models]

    def get_by_name(
        self,
        restaurant_id: UUID,
        name: str,
    ) -> Category | None:
        statement = select(CategoryModel).where(
            CategoryModel.restaurant_id == restaurant_id,
            CategoryModel.name == name.strip(),
        )

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def exists_by_name(
        self,
        restaurant_id: UUID,
        name: str,
        *,
        exclude_id: UUID | None = None,
    ) -> bool:
        statement = select(CategoryModel.id).where(
            CategoryModel.restaurant_id == restaurant_id,
            CategoryModel.name == name.strip(),
        )

        if exclude_id is not None:
            statement = statement.where(
                CategoryModel.id != exclude_id,
            )

        return self._session.scalars(statement.limit(1)).first() is not None
