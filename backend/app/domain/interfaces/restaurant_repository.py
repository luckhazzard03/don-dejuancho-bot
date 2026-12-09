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

    def list_by_tenant(
        self,
        tenant_id: UUID,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Restaurant]:
        """Consulta las sucursales de un comercio."""
        raise NotImplementedError

    def create(self, restaurant: Restaurant) -> Restaurant:
        """Registra una sucursal."""
        raise NotImplementedError
