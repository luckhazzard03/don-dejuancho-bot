from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.restaurant import Restaurant


class RestaurantRepository(ABC):
    """Contrato de persistencia del restaurante."""

    @abstractmethod
    def get_by_id(
        self,
        restaurant_id: UUID,
    ) -> Restaurant | None:
        """Consulta el restaurante por identificador."""

    @abstractmethod
    def get_by_slug(
        self,
        slug: str,
    ) -> Restaurant | None:
        """Consulta el restaurante por identificador comercial."""

    @abstractmethod
    def update(
        self,
        restaurant: Restaurant,
    ) -> None:
        """Actualiza la configuracion del restaurante."""
