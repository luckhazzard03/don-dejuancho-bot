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
