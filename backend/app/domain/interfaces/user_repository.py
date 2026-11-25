from abc import abstractmethod
from uuid import UUID

from app.domain.entities.user import User
from app.domain.enums.user_role import UserRole
from app.domain.interfaces.base_repository import BaseRepository
from app.domain.value_objects.phone_number import PhoneNumber


class UserRepository(BaseRepository[User]):
    """Contrato de persistencia de usuarios administrativos."""

    @abstractmethod
    def get_by_email(
        self,
        restaurant_id: UUID,
        email: str,
    ) -> User | None:
        """Consulta un usuario para autenticacion."""

    @abstractmethod
    def get_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> User | None:
        """Consulta un empleado por telefono."""

    @abstractmethod
    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> User | None:
        """Obtiene y bloquea un usuario."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        role: UserRole | None = None,
        active_only: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[User]:
        """Consulta los empleados del restaurante."""

    @abstractmethod
    def count_active_by_role(
        self,
        restaurant_id: UUID,
        role: UserRole,
    ) -> int:
        """Cuenta los empleados activos de un rol."""
