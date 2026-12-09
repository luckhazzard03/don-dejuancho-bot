from app.domain.entities.restaurant import Restaurant
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.base_mapper import BaseMapper
from app.models.restaurant import Restaurant as RestaurantModel


class RestaurantMapper(BaseMapper[Restaurant, RestaurantModel]):
    """Transformacion entre restaurante y modelo ORM."""

    def to_domain(self, model: RestaurantModel) -> Restaurant:
        return Restaurant(
            id=model.id,
            name=model.name,
            slug=model.slug,
            phone=PhoneNumber(model.phone) if model.phone else None,
            timezone=model.timezone,
            currency=model.currency,
            active=model.active,
            tenant_id=model.tenant_id,
        )

    def to_model(self, entity: Restaurant) -> RestaurantModel:
        model = RestaurantModel(id=entity.id)
        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Restaurant,
        model: RestaurantModel,
    ) -> RestaurantModel:
        if entity.id != model.id:
            raise ValidationError("El identificador del restaurante no coincide.")

        model.name = entity.name
        model.slug = entity.slug
        model.phone = entity.phone.value if entity.phone else None
        model.timezone = entity.timezone
        model.currency = entity.currency
        model.active = entity.active

        if entity.tenant_id is not None:
            model.tenant_id = entity.tenant_id

        return model
