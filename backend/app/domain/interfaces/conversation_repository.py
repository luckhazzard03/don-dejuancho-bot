from abc import abstractmethod
from datetime import datetime
from uuid import UUID

from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.interfaces.base_repository import BaseRepository
from app.domain.value_objects.phone_number import PhoneNumber


class ConversationRepository(BaseRepository[ConversationSession]):
    """Contrato de persistencia de conversaciones."""

    @abstractmethod
    def get_open_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
        *,
        for_update: bool = False,
    ) -> ConversationSession | None:
        """Consulta una conversacion activa o en atencion humana."""

    @abstractmethod
    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> ConversationSession | None:
        """Obtiene y bloquea una conversacion."""

    @abstractmethod
    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        status: ConversationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationSession]:
        """Consulta conversaciones mediante filtros."""

    @abstractmethod
    def list_expired(
        self,
        restaurant_id: UUID,
        *,
        before: datetime,
        limit: int = 100,
    ) -> list[ConversationSession]:
        """Consulta conversaciones activas cuyo plazo ha vencido."""

    @abstractmethod
    def list_by_assigned_user(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationSession]:
        """Consulta conversaciones asignadas a un empleado."""
