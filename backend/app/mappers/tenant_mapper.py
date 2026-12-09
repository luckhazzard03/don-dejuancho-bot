from app.domain.entities.tenant import Tenant
from app.domain.exceptions.validation import ValidationError
from app.mappers.base_mapper import BaseMapper
from app.models.tenant import Tenant as TenantModel


class TenantMapper(BaseMapper[Tenant, TenantModel]):
    """Transformacion entre comercio y modelo ORM."""

    def to_domain(self, model: TenantModel) -> Tenant:
        return Tenant(
            id=model.id,
            name=model.name,
            slug=model.slug,
            nit=model.nit,
            email=model.email,
            phone=model.phone,
            active=model.active,
        )

    def to_model(self, entity: Tenant) -> TenantModel:
        model = TenantModel(id=entity.id)
        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Tenant,
        model: TenantModel,
    ) -> TenantModel:
        if entity.id != model.id:
            raise ValidationError(
                "El identificador del comercio no coincide."
            )

        model.name = entity.name
        model.slug = entity.slug
        model.nit = entity.nit
        model.email = entity.email
        model.phone = entity.phone
        model.active = entity.active

        return model
