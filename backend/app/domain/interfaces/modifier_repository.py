from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.modifier import Modifier, ModifierGroup


class ModifierRepository(ABC):
    """Contrato de grupos y modificadores de productos."""

    @abstractmethod
    def get_group_by_id(
        self,
        restaurant_id: UUID,
        group_id: UUID,
    ) -> ModifierGroup | None:
        """Consulta un grupo de modificadores."""

    @abstractmethod
    def get_modifier_by_id(
        self,
        restaurant_id: UUID,
        modifier_id: UUID,
    ) -> Modifier | None:
        """Consulta un modificador."""

    @abstractmethod
    def list_groups_by_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[ModifierGroup]:
        """Consulta los grupos asociados a un producto."""

    @abstractmethod
    def list_modifiers_by_group(
        self,
        restaurant_id: UUID,
        group_id: UUID,
        *,
        selectable_only: bool = True,
    ) -> list[Modifier]:
        """Consulta los modificadores de un grupo."""

    @abstractmethod
    def get_modifiers_by_ids(
        self,
        restaurant_id: UUID,
        modifier_ids: tuple[UUID, ...],
        *,
        for_update: bool = False,
    ) -> list[Modifier]:
        """Consulta varios modificadores."""

    @abstractmethod
    def add_group(
        self,
        group: ModifierGroup,
    ) -> None:
        """Registra un grupo."""

    @abstractmethod
    def update_group(
        self,
        group: ModifierGroup,
    ) -> None:
        """Actualiza un grupo."""

    @abstractmethod
    def add_modifier(
        self,
        modifier: Modifier,
    ) -> None:
        """Registra un modificador."""

    @abstractmethod
    def update_modifier(
        self,
        modifier: Modifier,
    ) -> None:
        """Actualiza un modificador."""

    @abstractmethod
    def assign_group_to_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        group_id: UUID,
    ) -> None:
        """Asocia un grupo a un producto."""

    @abstractmethod
    def remove_group_from_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        group_id: UUID,
    ) -> None:
        """Elimina la asociacion entre producto y grupo."""
