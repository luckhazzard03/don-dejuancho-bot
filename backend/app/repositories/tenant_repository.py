from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.tenant import Tenant
from app.domain.exceptions import NotFoundError, ValidationError
from app.domain.interfaces.tenant_repository import TenantRepository
from app.mappers.tenant_mapper import TenantMapper
from app.models.tenant import Tenant as TenantModel


class SQLAlchemyTenantRepository(TenantRepository):
    """Persistencia de comercios SYNKORE."""

    def __init__(
        self,
        session: Session,
        mapper: TenantMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper if mapper is not None else TenantMapper()

    def _get_model(self, tenant_id: UUID) -> TenantModel | None:
        statement = select(TenantModel).where(
            TenantModel.id == tenant_id,
        )
        return self._session.scalars(statement).one_or_none()

    def get_by_id(self, tenant_id: UUID) -> Tenant | None:
        model = self._get_model(tenant_id)

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def get_by_slug(self, slug: str) -> Tenant | None:
        if not isinstance(slug, str):
            raise ValidationError(
                "El identificador debe ser texto.",
                field="slug",
            )

        slug = slug.strip().lower()

        if not slug or len(slug) > 100:
            raise ValidationError(
                "Identificador del comercio invalido.",
                field="slug",
            )

        statement = select(TenantModel).where(
            TenantModel.slug == slug,
        )

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return None

        return self._mapper.to_domain(model)

    def list_all(
        self,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Tenant]:
        if offset < 0 or not 1 <= limit <= 100:
            raise ValidationError("Paginacion invalida.")

        statement = select(TenantModel)

        if active_only:
            statement = statement.where(
                TenantModel.active.is_(True),
            )

        statement = (
            statement
            .order_by(TenantModel.name, TenantModel.id)
            .offset(offset)
            .limit(limit)
        )

        models = self._session.scalars(statement).all()

        return [
            self._mapper.to_domain(model)
            for model in models
        ]

    def count(self, *, active_only: bool = False) -> int:
        statement = select(func.count()).select_from(TenantModel)

        if active_only:
            statement = statement.where(
                TenantModel.active.is_(True),
            )

        return int(self._session.scalar(statement) or 0)

    def create(self, tenant: Tenant) -> Tenant:
        model = self._mapper.to_model(tenant)

        self._session.add(model)
        self._session.flush()

        return self._mapper.to_domain(model)

    def update(self, tenant: Tenant) -> None:
        model = self._get_model(tenant.id)

        if model is None:
            raise NotFoundError("Comercio", tenant.id)

        self._mapper.update_model(tenant, model)
        self._session.flush()
