from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects.money import Money
from app.mappers.base_mapper import BaseMapper
from app.models.modifier import Modifier as ModifierModel
from app.models.modifier import ModifierGroup as ModifierGroupModel


class ModifierMapper(BaseMapper[Modifier, ModifierModel]):
    """Transformacion de modificadores."""

    def to_domain(self, model: ModifierModel) -> Modifier:
        return Modifier(
            id=model.id,
            restaurant_id=model.restaurant_id,
            group_id=model.group_id,
            name=model.name,
            extra_price=Money(model.extra_price),
            active=model.active,
            available=model.available,
        )

    def to_model(self, entity: Modifier) -> ModifierModel:
        model = ModifierModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: Modifier,
        model: ModifierModel,
    ) -> ModifierModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del modificador no coincide.")

        model.group_id = entity.group_id
        model.name = entity.name
        model.extra_price = entity.extra_price.amount
        model.active = entity.active
        model.available = entity.available

        return model


class ModifierGroupMapper(BaseMapper[ModifierGroup, ModifierGroupModel]):
    """Transformacion de grupos de modificadores."""

    def to_domain(
        self,
        model: ModifierGroupModel,
    ) -> ModifierGroup:
        return ModifierGroup(
            id=model.id,
            restaurant_id=model.restaurant_id,
            name=model.name,
            min_select=model.min_select,
            max_select=model.max_select,
            active=model.active,
        )

    def to_model(
        self,
        entity: ModifierGroup,
    ) -> ModifierGroupModel:
        model = ModifierGroupModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
        )

        return self.update_model(entity, model)

    def update_model(
        self,
        entity: ModifierGroup,
        model: ModifierGroupModel,
    ) -> ModifierGroupModel:
        if entity.id != model.id or entity.restaurant_id != model.restaurant_id:
            raise ValidationError("La identidad del grupo no coincide.")

        model.name = entity.name
        model.min_select = entity.min_select
        model.max_select = entity.max_select
        model.active = entity.active

        return model
