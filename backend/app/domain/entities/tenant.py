from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ConflictError, ValidationError


@dataclass(slots=True)
class Tenant:
    """Empresa contratante de SYNKORE."""

    id: UUID
    name: str
    slug: str
    nit: str | None = None
    email: str | None = None
    phone: str | None = None
    active: bool = True

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.slug = self.slug.strip().lower()

        if not self.name or len(self.name) > 150:
            raise ValidationError(
                "Nombre del comercio invalido.",
                field="name",
            )

        if not self.slug or len(self.slug) > 100:
            raise ValidationError(
                "Identificador del comercio invalido.",
                field="slug",
            )

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def ensure_active(self) -> None:
        if not self.active:
            raise ConflictError(
                "El comercio no se encuentra activo.",
                code="TENANT_INACTIVE",
            )

    def can_operate(self) -> bool:
        return self.active
