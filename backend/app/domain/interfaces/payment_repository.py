from abc import abstractmethod
from uuid import UUID

from app.domain.entities.payment import Payment, PaymentMethod, PaymentRefund
from app.domain.interfaces.base_repository import BaseRepository


class PaymentRepository(BaseRepository[Payment]):
    """Contrato de persistencia de pagos y devoluciones."""

    @abstractmethod
    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Payment | None:
        """Obtiene y bloquea un pago."""

    @abstractmethod
    def get_by_idempotency_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> Payment | None:
        """Identifica una solicitud de pago previamente registrada."""

    @abstractmethod
    def lock_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> None:
        """Bloquea un pedido durante operaciones financieras."""

    @abstractmethod
    def list_by_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        *,
        for_update: bool = False,
    ) -> list[Payment]:
        """Consulta todos los pagos asociados a un pedido."""

    @abstractmethod
    def get_payment_method(
        self,
        restaurant_id: UUID,
        payment_method_id: UUID,
    ) -> PaymentMethod | None:
        """Consulta un metodo de pago."""

    @abstractmethod
    def get_method_by_code(
        self,
        restaurant_id: UUID,
        code: str,
    ) -> PaymentMethod | None:
        """Consulta un metodo de pago por codigo."""

    @abstractmethod
    def list_payment_methods(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[PaymentMethod]:
        """Consulta los metodos de pago configurados."""

    @abstractmethod
    def add_payment_method(
        self,
        entity: PaymentMethod,
    ) -> None:
        """Registra un metodo de pago."""

    @abstractmethod
    def update_payment_method(
        self,
        entity: PaymentMethod,
    ) -> None:
        """Actualiza un metodo de pago."""

    @abstractmethod
    def get_by_refund_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> PaymentRefund | None:
        """Recupera una devolucion mediante su clave de idempotencia."""
