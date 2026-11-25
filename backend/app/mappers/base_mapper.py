from abc import ABC, abstractmethod
from typing import Generic, TypeVar

EntityT = TypeVar("EntityT")
ModelT = TypeVar("ModelT")


class BaseMapper(ABC, Generic[EntityT, ModelT]):
    """Contrato de conversion entre dominio y persistencia."""

    @abstractmethod
    def to_domain(self, model: ModelT) -> EntityT:
        """Convierte un modelo ORM en una entidad de dominio."""

    @abstractmethod
    def to_model(self, entity: EntityT) -> ModelT:
        """Convierte una entidad en un nuevo modelo ORM."""

    @abstractmethod
    def update_model(
        self,
        entity: EntityT,
        model: ModelT,
    ) -> ModelT:
        """Actualiza un modelo ORM existente."""
