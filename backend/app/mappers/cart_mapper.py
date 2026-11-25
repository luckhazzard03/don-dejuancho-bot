from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from app.domain.entities.cart import (
    Cart,
    CartItem,
    CartItemModifier,
)
from app.domain.entities.modifier import Modifier
from app.domain.entities.product import Product
from app.domain.exceptions.validation import ValidationError
from app.models.cart import Cart as CartModel
from app.models.cart import CartItem as CartItemModel
from app.models.cart import CartItemModifier as CartItemModifierModel


@dataclass(slots=True)
class CartPersistenceData:
    """Registros ORM necesarios para persistir un carrito."""

    cart: CartModel
    items: list[CartItemModel]
    modifiers: list[CartItemModifierModel]


class CartItemModifierMapper:
    """Transformacion de adicionales seleccionados."""

    def to_domain(
        self,
        model: CartItemModifierModel,
        modifier: Modifier,
    ) -> CartItemModifier:
        if (
            model.modifier_id != modifier.id
            or model.restaurant_id != modifier.restaurant_id
        ):
            raise ValidationError("El adicional no coincide con el catalogo.")

        return CartItemModifier(
            id=model.id,
            modifier_id=model.modifier_id,
            name=modifier.name,
            unit_price=modifier.extra_price,
            quantity=model.quantity,
        )

    def to_model(
        self,
        entity: CartItemModifier,
        *,
        restaurant_id: UUID,
        cart_item_id: UUID,
    ) -> CartItemModifierModel:
        return CartItemModifierModel(
            id=entity.id,
            restaurant_id=restaurant_id,
            cart_item_id=cart_item_id,
            modifier_id=entity.modifier_id,
            quantity=entity.quantity,
        )


class CartItemMapper:
    """Transformacion de productos seleccionados."""

    def to_domain(
        self,
        model: CartItemModel,
        product: Product,
        modifiers: tuple[CartItemModifier, ...] = (),
    ) -> CartItem:
        if (
            model.product_id != product.id
            or model.restaurant_id != product.restaurant_id
        ):
            raise ValidationError("El producto no coincide con el catalogo.")

        return CartItem(
            id=model.id,
            product_id=model.product_id,
            product_name=product.name,
            unit_price=product.price,
            quantity=model.quantity,
            modifiers=modifiers,
            notes=model.notes,
        )

    def to_model(
        self,
        entity: CartItem,
        *,
        restaurant_id: UUID,
        cart_id: UUID,
    ) -> CartItemModel:
        return CartItemModel(
            id=entity.id,
            restaurant_id=restaurant_id,
            cart_id=cart_id,
            product_id=entity.product_id,
            quantity=entity.quantity,
            notes=entity.notes,
        )


class CartMapper:
    """Transformacion del agregado completo del carrito."""

    def __init__(self) -> None:
        self._item_mapper = CartItemMapper()
        self._modifier_mapper = CartItemModifierMapper()

    def to_domain(
        self,
        model: CartModel,
        *,
        items: Sequence[CartItemModel],
        modifiers: Sequence[CartItemModifierModel],
        products: Mapping[UUID, Product],
        catalog_modifiers: Mapping[UUID, Modifier],
    ) -> Cart:
        items_by_id = {item.id: item for item in items}

        if len(items_by_id) != len(items):
            raise ValidationError("Existen productos del carrito duplicados.")

        for item in items:
            if item.restaurant_id != model.restaurant_id or item.cart_id != model.id:
                raise ValidationError("El producto no pertenece al carrito.")

        modifiers_by_item: dict[UUID, list[CartItemModifier]] = {}

        modifier_ids: set[UUID] = set()

        for modifier in modifiers:
            if (
                modifier.restaurant_id != model.restaurant_id
                or modifier.cart_item_id not in items_by_id
            ):
                raise ValidationError("El adicional no pertenece al carrito.")

            if modifier.id in modifier_ids:
                raise ValidationError(
                    "Existen identificadores de adicionales duplicados."
                )

            modifier_ids.add(modifier.id)

            catalog_modifier = catalog_modifiers.get(modifier.modifier_id)

            if catalog_modifier is None:
                raise ValidationError("No se encontro el adicional en el catalogo.")

            domain_modifier = self._modifier_mapper.to_domain(
                modifier,
                catalog_modifier,
            )

            modifiers_by_item.setdefault(
                modifier.cart_item_id,
                [],
            ).append(domain_modifier)

        domain_items = []

        for item in items:
            product = products.get(item.product_id)

            if product is None:
                raise ValidationError("No se encontro el producto en el catalogo.")

            domain_item = self._item_mapper.to_domain(
                item,
                product,
                tuple(modifiers_by_item.get(item.id, [])),
            )

            domain_items.append(domain_item)

        return Cart(
            id=model.id,
            restaurant_id=model.restaurant_id,
            customer_id=model.customer_id,
            status=model.status,
            expires_at=model.expires_at,
            notes=model.notes,
            _items=domain_items,
        )

    def to_model(
        self,
        entity: Cart,
    ) -> CartPersistenceData:
        model = CartModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            customer_id=entity.customer_id,
        )

        return self.to_persistence(
            entity,
            model,
        )

    def update_model(
        self,
        entity: Cart,
        model: CartModel,
    ) -> CartModel:
        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.customer_id != model.customer_id
        ):
            raise ValidationError("La identidad del carrito no coincide.")

        model.status = entity.status
        model.expires_at = entity.expires_at
        model.notes = entity.notes

        return model

    def to_persistence(
        self,
        entity: Cart,
        model: CartModel,
    ) -> CartPersistenceData:
        items = []
        modifiers = []

        for item in entity.items:
            item_model = self._item_mapper.to_model(
                item,
                restaurant_id=entity.restaurant_id,
                cart_id=entity.id,
            )

            items.append(item_model)

            for modifier in item.modifiers:
                modifier_model = self._modifier_mapper.to_model(
                    modifier,
                    restaurant_id=entity.restaurant_id,
                    cart_item_id=item.id,
                )

                modifiers.append(modifier_model)

        self.update_model(entity, model)

        return CartPersistenceData(
            cart=model,
            items=items,
            modifiers=modifiers,
        )
