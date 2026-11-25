from abc import abstractmethod
from uuid import UUID

from app.domain.entities.category import Category
from app.domain.interfaces.base_repository import BaseRepository


class CategoryRepository(BaseRepository[Category]):
    """Contrato de persistencia de categorias."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Category]:
        """Consulta las categorias del restaurante."""

    @abstractmethod
    def get_by_name(
        self,
        restaurant_id: UUID,
        name: str,
    ) -> Category | None:
        """Busca una categoria por nombre."""

    @abstractmethod
    def exists_by_name(
        self,
        restaurant_id: UUID,
        name: str,
        *,
        exclude_id: UUID | None = None,
    ) -> bool:
        """Comprueba si existe una categoria con ese nombre."""
