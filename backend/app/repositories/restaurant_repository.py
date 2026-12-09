from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.restaurant import Restaurant
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.restaurant_repository import RestaurantRepository
from app.mappers.restaurant_mapper import RestaurantMapper
from app.models.restaurant import Restaurant as RestaurantModel


class SQLAlchemyRestaurantRepository(RestaurantRepository):
    """Persistencia de la configuracion del restaurante."""

    def __init__(
        self,
        session: Session,
        mapper: RestaurantMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper if mapper is not None else RestaurantMapper()

    def _get_model(
        self,
        restaurant_id: UUID,
    ) -> RestaurantModel | None:
        statement = select(RestaurantModel).where(
            RestaurantModel.id == restaurant_id,
        )

        return self._session.scalars(statement).one_or_none()

    def get_by_id(
        self,
        restaurant_id: UUID,
    ) -> Restaurant | None:
        model = self._get_model(restaurant_id)

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def get_by_slug(
        self,
        slug: str,
    ) -> Restaurant | None:
        if not isinstance(slug, str):
            raise ValidationError(
                "El identificador debe ser texto.",
                field="slug",
            )

        slug = slug.strip().lower()

        if not slug or len(slug) > 100:
            raise ValidationError(
                "Identificador del restaurante invalido.",
                field="slug",
            )

        statement = select(RestaurantModel).where(
            RestaurantModel.slug == slug,
        )

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def update(
        self,
        restaurant: Restaurant,
    ) -> None:
        model = self._get_model(restaurant.id)

        if model is None:
            raise NotFoundError(
                "Restaurante",
                restaurant.id,
            )

        self._mapper.update_model(restaurant, model)
        self._session.flush()

    def list_by_tenant(
        self,
        tenant_id: UUID,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Restaurant]:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValidationError("Paginacion invalida.")

        statement = select(RestaurantModel).where(
            RestaurantModel.tenant_id == tenant_id,
        )

        if active_only:
            statement = statement.where(
                RestaurantModel.active.is_(True),
            )

        statement = (
            statement
            .order_by(RestaurantModel.name, RestaurantModel.id)
            .offset(offset)
            .limit(limit)
        )

        models = self._session.scalars(statement).all()

        return [
            self._mapper.to_domain(model)
            for model in models
        ]

    def create(self, restaurant: Restaurant) -> Restaurant:
        if restaurant.tenant_id is None:
            raise ValidationError(
                "La sucursal debe pertenecer a un comercio.",
                field="tenant_id",
            )

        model = self._mapper.to_model(restaurant)

        self._session.add(model)
        self._session.flush()

        return self._mapper.to_domain(model)
