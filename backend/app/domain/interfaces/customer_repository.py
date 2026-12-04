from abc import abstractmethod
from uuid import UUID

from app.domain.entities.customer import Customer, CustomerAddress
from app.domain.interfaces.base_repository import BaseRepository
from app.domain.value_objects.phone_number import PhoneNumber


class CustomerRepository(BaseRepository[Customer]):
    """Contrato de persistencia de clientes."""

    @abstractmethod
    def get_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> Customer | None:
        """Identifica un cliente por su telefono."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
        search: str | None = None,
        active: bool | None = None,
    ) -> list[Customer]:
        """Consulta los clientes del restaurante."""

    @abstractmethod
    def count_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        search: str | None = None,
        active: bool | None = None,
    ) -> int:
        """Cuenta los clientes segun los filtros aplicados."""

    @abstractmethod
    def get_address_by_id(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        address_id: UUID,
    ) -> CustomerAddress | None:
        """Consulta una direccion perteneciente al cliente."""

    @abstractmethod
    def list_addresses(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[CustomerAddress]:
        """Consulta las direcciones del cliente."""

    @abstractmethod
    def get_default_address(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> CustomerAddress | None:
        """Consulta la direccion principal."""

    @abstractmethod
    def add_address(
        self,
        address: CustomerAddress,
    ) -> None:
        """Registra una direccion."""

    @abstractmethod
    def update_address(
        self,
        address: CustomerAddress,
    ) -> None:
        """Actualiza una direccion."""

    @abstractmethod
    def clear_default_addresses(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
    ) -> None:
        """Retira la configuracion de direccion principal."""
