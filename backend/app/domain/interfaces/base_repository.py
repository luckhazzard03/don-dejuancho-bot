from abc import ABC, abstractmethod
from typing import Generic, TypeVar
from uuid import UUID

EntityT = TypeVar("EntityT")


class BaseRepository(ABC, Generic[EntityT]):
    """Contrato base para repositorios de entidades."""

    @abstractmethod
    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> EntityT | None:
        """Obtiene una entidad dentro del restaurante."""

    @abstractmethod
    def add(self, entity: EntityT) -> None:
        """Registra una nueva entidad."""

    @abstractmethod
    def update(self, entity: EntityT) -> None:
        """Actualiza una entidad existente."""
