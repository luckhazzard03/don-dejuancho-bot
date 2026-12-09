from dataclasses import dataclass
from uuid import UUID

from app.domain.exceptions import ConflictError, ValidationError
from app.domain.value_objects import PhoneNumber


@dataclass(slots=True)
class Restaurant:
    """Entidad de dominio del restaurante."""

    id: UUID
    name: str
    slug: str
    phone: PhoneNumber | None = None
    timezone: str = "America/Bogota"
    currency: str = "COP"
    active: bool = True
    tenant_id: UUID | None = None

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        self.slug = self.slug.strip().lower()
        self.currency = self.currency.strip().upper()

        if not self.name or len(self.name) > 150:
            raise ValidationError(
                "Nombre del restaurante invalido.",
                field="name",
            )

        if not self.slug or len(self.slug) > 100:
            raise ValidationError(
                "Identificador del restaurante invalido.",
                field="slug",
            )

        if self.currency != "COP":
            raise ValidationError(
                "La moneda debe ser COP.",
                field="currency",
            )

    def activate(self) -> None:
        self.active = True

    def deactivate(self) -> None:
        self.active = False

    def ensure_active(self) -> None:
        if not self.active:
            raise ConflictError(
                "El restaurante no se encuentra activo.",
                code="RESTAURANT_INACTIVE",
            )

    def can_operate(self) -> bool:
        return self.active
