from app.domain.entities.category import Category
from app.domain.exceptions.validation import ValidationError
from app.mappers.base_mapper import BaseMapper
from app.models.category import Category as CategoryModel


class CategoryMapper(BaseMapper[Category, CategoryModel]):
    """Transformacion entre categoria y modelo ORM."""

    def to_domain(self, model: CategoryModel) -> Category:
        return Category(
            id=model.id,
            restaurant_id=model.restaurant_id,
            name=model.name,
            description=model.description,
            sort_order=model.sort_order,
            active=model.active,
        )

    def to_model(self, entity: Category) -> CategoryModel:
        model = CategoryModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Category,
        model: CategoryModel,
    ) -> CategoryModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad de la categoria no coincide.")

        model.name = entity.name
        model.description = entity.description
        model.sort_order = entity.sort_order
        model.active = entity.active

        return model
