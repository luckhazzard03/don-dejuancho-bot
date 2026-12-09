from abc import ABC, abstractmethod
from uuid import UUID

from app.domain.entities.tenant import Tenant


class TenantRepository(ABC):
    """Contrato de persistencia de comercios."""

    @abstractmethod
    def get_by_id(self, tenant_id: UUID) -> Tenant | None:
        raise NotImplementedError

    @abstractmethod
    def get_by_slug(self, slug: str) -> Tenant | None:
        raise NotImplementedError

    @abstractmethod
    def list_all(
        self,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Tenant]:
        raise NotImplementedError

    @abstractmethod
    def count(self, *, active_only: bool = False) -> int:
        raise NotImplementedError

    @abstractmethod
    def create(self, tenant: Tenant) -> Tenant:
        raise NotImplementedError

    @abstractmethod
    def update(self, tenant: Tenant) -> None:
        raise NotImplementedError
