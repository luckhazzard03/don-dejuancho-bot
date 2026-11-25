from abc import abstractmethod
from uuid import UUID

from app.domain.entities.cart import Cart
from app.domain.interfaces.base_repository import BaseRepository


class CartRepository(BaseRepository[Cart]):
    """Contrato de persistencia de carritos."""

    @abstractmethod
    def get_active_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        for_update: bool = False,
    ) -> Cart | None:
        """Obtiene el carrito con estado ACTIVE."""

    @abstractmethod
    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Cart | None:
        """Obtiene y bloquea el carrito durante la transaccion."""

    @abstractmethod
    def list_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Cart]:
        """Consulta el historial de carritos."""
