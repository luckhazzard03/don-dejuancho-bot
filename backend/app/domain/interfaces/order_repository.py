from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.entities.order import Order
from app.domain.enums.order_status import OrderStatus
from app.domain.interfaces.base_repository import BaseRepository


class OrderRepository(BaseRepository[Order]):
    """Contrato de persistencia de pedidos."""

    @abstractmethod
    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Order | None:
        """Obtiene y bloquea un pedido."""

    @abstractmethod
    def get_by_number(
        self,
        restaurant_id: UUID,
        order_number: str,
    ) -> Order | None:
        """Consulta un pedido por su numero comercial."""

    @abstractmethod
    def get_by_cart(
        self,
        restaurant_id: UUID,
        cart_id: UUID,
    ) -> Order | None:
        """Consulta el pedido generado desde un carrito."""

    @abstractmethod
    def list_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        """Consulta el historial de pedidos del cliente."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        status: OrderStatus | None = None,
        created_from: datetime | None = None,
        created_until: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        """Consulta pedidos mediante filtros."""

    @abstractmethod
    def count_by_status(
        self,
        restaurant_id: UUID,
        status: OrderStatus,
    ) -> int:
        """Cuenta los pedidos por estado."""
