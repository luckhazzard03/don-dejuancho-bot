from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError

from app.domain.entities.restaurant import Restaurant
from app.domain.entities.tenant import Tenant
from app.domain.exceptions import ConflictError, NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork


class TenantService:
    """Gestion administrativa de comercios SYNKORE."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def _get_tenant(self, tenant_id: UUID) -> Tenant:
        tenant = self._uow.tenants.get_by_id(tenant_id)

        if tenant is None:
            raise NotFoundError("Comercio", tenant_id)

        return tenant

    def create_tenant(
        self,
        name: str,
        slug: str,
        *,
        nit: str | None = None,
        email: str | None = None,
        phone: str | None = None,
    ) -> Tenant:
        tenant = Tenant(
            id=uuid4(),
            name=name,
            slug=slug,
            nit=nit,
            email=email,
            phone=phone,
        )

        with self._uow:
            if self._uow.tenants.get_by_slug(tenant.slug):
                raise ConflictError(
                    "El identificador del comercio ya existe.",
                    code="TENANT_ALREADY_EXISTS",
                )

            try:
                result = self._uow.tenants.create(tenant)
                self._uow.commit()
            except IntegrityError as exc:
                raise ConflictError(
                    "No fue posible registrar el comercio.",
                    code="TENANT_INTEGRITY_CONFLICT",
                ) from exc

            return result

    def get_tenant(self, tenant_id: UUID) -> Tenant:
        with self._uow:
            return self._get_tenant(tenant_id)

    def list_tenants(
        self,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Tenant], int]:
        with self._uow:
            tenants = self._uow.tenants.list_all(
                active_only=active_only,
                offset=offset,
                limit=limit,
            )

            total = self._uow.tenants.count(
                active_only=active_only,
            )

            return tenants, total

    def update_tenant(
        self,
        tenant_id: UUID,
        *,
        name: str,
        nit: str | None,
        email: str | None,
        phone: str | None,
    ) -> Tenant:
        with self._uow:
            current = self._get_tenant(tenant_id)

            tenant = Tenant(
                id=current.id,
                name=name,
                slug=current.slug,
                nit=nit,
                email=email,
                phone=phone,
                active=current.active,
            )

            self._uow.tenants.update(tenant)
            self._uow.commit()

            return tenant

    def set_tenant_active(
        self,
        tenant_id: UUID,
        active: bool,
    ) -> Tenant:
        with self._uow:
            tenant = self._get_tenant(tenant_id)

            if active:
                tenant.activate()
            else:
                tenant.deactivate()

            self._uow.tenants.update(tenant)
            self._uow.commit()

            return tenant

    def activate_tenant(self, tenant_id: UUID) -> Tenant:
        return self.set_tenant_active(tenant_id, True)

    def suspend_tenant(self, tenant_id: UUID) -> Tenant:
        return self.set_tenant_active(tenant_id, False)

    def list_restaurants(
        self,
        tenant_id: UUID,
        *,
        active_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> list[Restaurant]:
        with self._uow:
            self._get_tenant(tenant_id)

            return self._uow.restaurants.list_by_tenant(
                tenant_id,
                active_only=active_only,
                offset=offset,
                limit=limit,
            )

    def create_restaurant(
        self,
        tenant_id: UUID,
        name: str,
        slug: str,
    ) -> Restaurant:
        restaurant = Restaurant(
            id=uuid4(),
            name=name,
            slug=slug,
            tenant_id=tenant_id,
        )

        with self._uow:
            tenant = self._get_tenant(tenant_id)
            tenant.ensure_active()

            if self._uow.restaurants.get_by_slug(
                restaurant.slug,
            ):
                raise ConflictError(
                    "El identificador de la sucursal ya existe.",
                    code="RESTAURANT_ALREADY_EXISTS",
                )

            try:
                result = self._uow.restaurants.create(
                    restaurant,
                )
                self._uow.commit()
            except IntegrityError as exc:
                raise ConflictError(
                    "No fue posible registrar la sucursal.",
                    code="RESTAURANT_INTEGRITY_CONFLICT",
                ) from exc

            return result

    def set_restaurant_active(
        self,
        tenant_id: UUID,
        restaurant_id: UUID,
        active: bool,
    ) -> Restaurant:
        with self._uow:
            tenant = self._get_tenant(tenant_id)

            restaurant = self._uow.restaurants.get_by_id(
                restaurant_id,
            )

            if (
                restaurant is None
                or restaurant.tenant_id != tenant_id
            ):
                raise NotFoundError(
                    "Sucursal",
                    restaurant_id,
                )

            if active:
                tenant.ensure_active()
                restaurant.activate()
            else:
                restaurant.deactivate()

            self._uow.restaurants.update(restaurant)
            self._uow.commit()

            return restaurant
