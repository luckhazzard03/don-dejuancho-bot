from app.domain.entities.product import Product
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.money import Money
from app.mappers.base_mapper import BaseMapper
from app.models.product import Product as ProductModel


class ProductMapper(BaseMapper[Product, ProductModel]):
    """Transformacion entre producto y modelo ORM."""

    def to_domain(self, model: ProductModel) -> Product:
        return Product(
            id=model.id,
            restaurant_id=model.restaurant_id,
            category_id=model.category_id,
            name=model.name,
            price=Money(model.price),
            description=model.description,
            image_url=model.image_url,
            active=model.active,
            available=model.available,
            price_verified=model.price_verified,
        )

    def to_model(self, entity: Product) -> ProductModel:
        model = ProductModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Product,
        model: ProductModel,
    ) -> ProductModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del producto no coincide.")

        model.category_id = entity.category_id
        model.name = entity.name
        model.price = entity.price.amount
        model.description = entity.description
        model.image_url = entity.image_url
        model.active = entity.active
        model.available = entity.available
        model.price_verified = entity.price_verified

        return model
