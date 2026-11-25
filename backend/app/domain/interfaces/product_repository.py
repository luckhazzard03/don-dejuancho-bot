from abc import abstractmethod
from uuid import UUID

from app.domain.entities.product import Product
from app.domain.interfaces.base_repository import BaseRepository


class ProductRepository(BaseRepository[Product]):
    """Contrato de persistencia de productos."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        sellable_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        """Consulta los productos del restaurante."""

    @abstractmethod
    def list_by_category(
        self,
        restaurant_id: UUID,
        category_id: UUID,
        *,
        sellable_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Product]:
        """Consulta los productos de una categoria."""

    @abstractmethod
    def search(
        self,
        restaurant_id: UUID,
        query: str,
        *,
        sellable_only: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> list[Product]:
        """Busca productos por nombre o descripcion."""

    @abstractmethod
    def get_by_ids(
        self,
        restaurant_id: UUID,
        product_ids: tuple[UUID, ...],
        *,
        for_update: bool = False,
    ) -> list[Product]:
        """Consulta varios productos en una operacion."""

    @abstractmethod
    def count_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        sellable_only: bool = True,
    ) -> int:
        """Cuenta los productos del restaurante."""
