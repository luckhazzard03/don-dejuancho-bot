from collections import Counter
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.domain.entities.modifier import Modifier, ModifierGroup
from app.domain.exceptions.not_found import NotFoundError
from app.domain.exceptions.validation import ValidationError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import Money


@dataclass(frozen=True, slots=True)
class ModifierOptionGroup:
    group: ModifierGroup
    modifiers: tuple[Modifier, ...]


class ModifierService:
    """Consulta y validacion de modificadores."""

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow

    def _ensure_product(
        self,
        restaurant_id: UUID,
        product_id: UUID,
    ) -> None:
        restaurant = self._uow.restaurants.get_by_id(restaurant_id)

        if restaurant is None:
            raise NotFoundError("Restaurante", restaurant_id)

        restaurant.ensure_active()

        product = self._uow.products.get_by_id(
            restaurant_id,
            product_id,
        )

        if product is None:
            raise NotFoundError("Producto", product_id)

        product.ensure_sellable()

        category = self._uow.categories.get_by_id(
            restaurant_id,
            product.category_id,
        )

        if category is None or not category.active:
            raise NotFoundError("Categoria", product.category_id)

    def list_options(
        self, restaurant_id: UUID, product_id: UUID
    ) -> list[ModifierOptionGroup]:
        with self._uow:
            result = self.list_options_in_transaction(restaurant_id, product_id)
            return result

    def list_options_in_transaction(
        self, restaurant_id: UUID, product_id: UUID
    ) -> list[ModifierOptionGroup]:
        self._ensure_product(restaurant_id, product_id)
        groups = self._uow.modifiers.list_groups_by_product(
            restaurant_id, product_id, active_only=True
        )
        return [
            ModifierOptionGroup(
                group=group,
                modifiers=tuple(
                    self._uow.modifiers.list_modifiers_by_group(
                        restaurant_id, group.id, selectable_only=True
                    )
                ),
            )
            for group in groups
        ]

    def validate_selection(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        selections: tuple[tuple[UUID, int], ...],
    ) -> tuple[tuple[Modifier, int], ...]:
        with self._uow:
            return self.validate_in_transaction(
                restaurant_id,
                product_id,
                selections,
            )

    def validate_in_transaction(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        selections: tuple[tuple[UUID, int], ...],
    ) -> tuple[tuple[Modifier, int], ...]:
        self._ensure_product(restaurant_id, product_id)

        groups = self._uow.modifiers.list_groups_by_product(
            restaurant_id,
            product_id,
            active_only=True,
        )

        groups_by_id = {group.id: group for group in groups}

        quantities: Counter[UUID] = Counter()
        seen: set[UUID] = set()
        result: list[tuple[Modifier, int]] = []

        for modifier_id, quantity in selections:
            if type(quantity) is not int or quantity <= 0:
                raise ValidationError(
                    "Cantidad de modificador invalida.",
                    field="quantity",
                )

            if modifier_id in seen:
                raise ValidationError(
                    "Modificador duplicado.",
                    field="modifier_id",
                )

            seen.add(modifier_id)

        modifiers = (
            self._uow.modifiers.get_modifiers_by_ids(
                restaurant_id,
                tuple(seen),
            )
            if seen
            else []
        )

        modifiers_by_id = {modifier.id: modifier for modifier in modifiers}

        for modifier_id, quantity in selections:
            modifier = modifiers_by_id.get(modifier_id)

            if modifier is None:
                raise NotFoundError("Modificador", modifier_id)

            if modifier.group_id not in groups_by_id:
                raise ValidationError(
                    "Modificador no asociado al producto.",
                    field="modifier_id",
                )

            modifier.ensure_selectable()

            quantities[modifier.group_id] += quantity
            result.append((modifier, quantity))

        for group in groups:
            group.validate_selection(quantities[group.id])

        return tuple(result)

    def create_group(
        self,
        restaurant_id: UUID,
        name: str,
        *,
        min_select: int = 0,
        max_select: int = 1,
    ) -> ModifierGroup:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(restaurant_id)

            if restaurant is None:
                raise NotFoundError("Restaurante", restaurant_id)

            restaurant.ensure_active()

            group = ModifierGroup(
                id=uuid4(),
                restaurant_id=restaurant_id,
                name=name,
                min_select=min_select,
                max_select=max_select,
            )

            self._uow.modifiers.add_group(group)
            self._uow.commit()

            return group

    def create_modifier(
        self,
        restaurant_id: UUID,
        group_id: UUID,
        name: str,
        extra_price: Money,
    ) -> Modifier:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(restaurant_id)

            if restaurant is None:
                raise NotFoundError("Restaurante", restaurant_id)

            restaurant.ensure_active()

            group = self._uow.modifiers.get_group_by_id(
                restaurant_id,
                group_id,
            )

            if group is None or not group.active:
                raise NotFoundError("Grupo de adicionales", group_id)

            modifier = Modifier(
                id=uuid4(),
                restaurant_id=restaurant_id,
                group_id=group_id,
                name=name,
                extra_price=extra_price,
            )

            self._uow.modifiers.add_modifier(modifier)
            self._uow.commit()

            return modifier

    def assign_group(
        self,
        restaurant_id: UUID,
        product_id: UUID,
        group_id: UUID,
    ) -> None:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_id(restaurant_id)

            if restaurant is None:
                raise NotFoundError("Restaurante", restaurant_id)

            restaurant.ensure_active()

            product = self._uow.products.get_by_id(
                restaurant_id,
                product_id,
            )

            if product is None:
                raise NotFoundError("Producto", product_id)

            group = self._uow.modifiers.get_group_by_id(
                restaurant_id,
                group_id,
            )

            if group is None or not group.active:
                raise NotFoundError("Grupo de adicionales", group_id)

            self._uow.modifiers.assign_group_to_product(
                restaurant_id,
                product_id,
                group_id,
            )

            self._uow.commit()
