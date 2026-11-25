from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.entities.cart import Cart
from app.domain.enums.cart_status import CartStatus
from app.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.domain.interfaces.cart_repository import CartRepository
from app.domain.interfaces.modifier_repository import ModifierRepository
from app.domain.interfaces.product_repository import ProductRepository
from app.mappers.cart_mapper import CartMapper, CartPersistenceData
from app.models.cart import Cart as CartModel
from app.models.cart import CartItem as CartItemModel
from app.models.cart import CartItemModifier as CartItemModifierModel
from app.repositories.modifier_repository import SQLAlchemyModifierRepository
from app.repositories.product_repository import SQLAlchemyProductRepository


class SQLAlchemyCartRepository(CartRepository):
    """Persistencia del agregado completo del carrito."""

    def __init__(
        self,
        session: Session,
        mapper: CartMapper | None = None,
        product_repository: ProductRepository | None = None,
        modifier_repository: ModifierRepository | None = None,
    ) -> None:
        self._session = session

        self._mapper = mapper if mapper is not None else CartMapper()

        self._product_repository = (
            product_repository
            if product_repository is not None
            else SQLAlchemyProductRepository(session)
        )

        self._modifier_repository = (
            modifier_repository
            if modifier_repository is not None
            else SQLAlchemyModifierRepository(session)
        )

    @staticmethod
    def _validate_pagination(limit: int, offset: int) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "El limite debe estar entre 1 y 500.",
                field="limit",
            )

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValidationError(
                "El desplazamiento debe ser mayor o igual a cero.",
                field="offset",
            )

    def _base_statement(self, restaurant_id: UUID):
        return select(CartModel).where(
            CartModel.restaurant_id == restaurant_id,
        )

    @staticmethod
    def _apply_lock(statement, for_update: bool):
        if for_update:
            return statement.with_for_update().execution_options(
                populate_existing=True,
            )

        return statement.execution_options(
            populate_existing=True,
        )

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
        *,
        for_update: bool = False,
    ) -> CartModel | None:
        statement = self._base_statement(
            restaurant_id,
        ).where(
            CartModel.id == entity_id,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        return self._session.scalars(statement).one_or_none()

    def _load_items(
        self,
        restaurant_id: UUID,
        cart_ids: tuple[UUID, ...],
    ) -> list[CartItemModel]:
        if not cart_ids:
            return []

        statement = (
            select(CartItemModel)
            .where(
                CartItemModel.restaurant_id == restaurant_id,
                CartItemModel.cart_id.in_(cart_ids),
            )
            .order_by(
                CartItemModel.created_at.asc(),
                CartItemModel.id.asc(),
            )
            .execution_options(populate_existing=True)
        )

        return list(
            self._session.scalars(statement).all(),
        )

    def _load_modifiers(
        self,
        restaurant_id: UUID,
        item_ids: tuple[UUID, ...],
    ) -> list[CartItemModifierModel]:
        if not item_ids:
            return []

        statement = (
            select(CartItemModifierModel)
            .where(
                CartItemModifierModel.restaurant_id == restaurant_id,
                CartItemModifierModel.cart_item_id.in_(item_ids),
            )
            .order_by(
                CartItemModifierModel.created_at.asc(),
                CartItemModifierModel.id.asc(),
            )
            .execution_options(populate_existing=True)
        )

        return list(
            self._session.scalars(statement).all(),
        )

    def _hydrate_many(
        self,
        restaurant_id: UUID,
        models: Sequence[CartModel],
    ) -> list[Cart]:
        if not models:
            return []

        cart_ids = tuple(model.id for model in models)

        items = self._load_items(
            restaurant_id,
            cart_ids,
        )

        item_ids = tuple(item.id for item in items)

        modifiers = self._load_modifiers(
            restaurant_id,
            item_ids,
        )

        product_ids = tuple(dict.fromkeys(item.product_id for item in items))

        modifier_ids = tuple(
            dict.fromkeys(modifier.modifier_id for modifier in modifiers)
        )

        products = (
            self._product_repository.get_by_ids(
                restaurant_id,
                product_ids,
            )
            if product_ids
            else []
        )

        catalog_modifiers = (
            self._modifier_repository.get_modifiers_by_ids(
                restaurant_id,
                modifier_ids,
            )
            if modifier_ids
            else []
        )

        products_by_id = {product.id: product for product in products}

        catalog_modifiers_by_id = {
            modifier.id: modifier for modifier in catalog_modifiers
        }

        items_by_cart = {}

        for item in items:
            items_by_cart.setdefault(
                item.cart_id,
                [],
            ).append(item)

        modifiers_by_item = {}

        for modifier in modifiers:
            modifiers_by_item.setdefault(
                modifier.cart_item_id,
                [],
            ).append(modifier)

        carts = []

        for model in models:
            cart_items = items_by_cart.get(
                model.id,
                [],
            )

            cart_modifiers = [
                modifier
                for item in cart_items
                for modifier in modifiers_by_item.get(
                    item.id,
                    [],
                )
            ]

            cart = self._mapper.to_domain(
                model,
                items=cart_items,
                modifiers=cart_modifiers,
                products=products_by_id,
                catalog_modifiers=catalog_modifiers_by_id,
            )

            carts.append(cart)

        return carts

    def _hydrate(
        self,
        model: CartModel | None,
    ) -> Cart | None:
        if model is None:
            return None

        return self._hydrate_many(
            model.restaurant_id,
            [model],
        )[0]

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Cart | None:
        return self._hydrate(
            self._get_model(
                restaurant_id,
                entity_id,
            ),
        )

    def get_active_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        for_update: bool = False,
    ) -> Cart | None:
        statement = self._base_statement(
            restaurant_id,
        ).where(
            CartModel.customer_id == customer_id,
            CartModel.status == CartStatus.ACTIVE,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        return self._hydrate(model)

    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Cart | None:
        return self._hydrate(
            self._get_model(
                restaurant_id,
                entity_id,
                for_update=True,
            ),
        )

    def list_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Cart]:
        self._validate_pagination(limit, offset)

        statement = (
            self._base_statement(restaurant_id)
            .where(
                CartModel.customer_id == customer_id,
            )
            .order_by(
                CartModel.created_at.desc(),
                CartModel.id.desc(),
            )
            .limit(limit)
            .offset(offset)
            .execution_options(populate_existing=True)
        )

        models = self._session.scalars(statement).all()

        return self._hydrate_many(
            restaurant_id,
            models,
        )

    @staticmethod
    def _validate_persistence_data(
        data: CartPersistenceData,
    ) -> None:
        item_ids = [item.id for item in data.items]
        modifier_ids = [modifier.id for modifier in data.modifiers]

        if len(item_ids) != len(set(item_ids)):
            raise ValidationError("Existen identificadores de productos duplicados.")

        if len(modifier_ids) != len(set(modifier_ids)):
            raise ValidationError("Existen identificadores de adicionales duplicados.")

    @staticmethod
    def _validate_status_transition(
        current: CartStatus,
        desired: CartStatus,
    ) -> None:
        if not isinstance(desired, CartStatus):
            raise ValidationError(
                "Estado del carrito invalido.",
                field="status",
            )

        if current != CartStatus.ACTIVE and current != desired:
            raise ConflictError(
                "No se puede cambiar el estado de un carrito finalizado.",
                code="CART_TERMINAL_STATE",
            )

    @staticmethod
    def _item_signature(items):
        return {
            item.id: (
                item.product_id,
                item.quantity,
                item.notes,
            )
            for item in items
        }

    @staticmethod
    def _modifier_signature(modifiers):
        return {
            modifier.id: (
                modifier.cart_item_id,
                modifier.modifier_id,
                modifier.quantity,
            )
            for modifier in modifiers
        }

    def _validate_terminal_cart(
        self,
        model: CartModel,
        data: CartPersistenceData,
        existing_items: list[CartItemModel],
        existing_modifiers: list[CartItemModifierModel],
    ) -> None:
        if model.status == CartStatus.ACTIVE:
            return

        unchanged = (
            model.notes == data.cart.notes
            and model.expires_at == data.cart.expires_at
            and self._item_signature(existing_items) == self._item_signature(data.items)
            and self._modifier_signature(existing_modifiers)
            == self._modifier_signature(data.modifiers)
        )

        if not unchanged:
            raise ConflictError(
                "No se puede modificar un carrito finalizado.",
                code="CART_TERMINAL_STATE",
            )

    def add(self, entity: Cart) -> None:
        """Persiste un nuevo carrito y todos sus componentes."""

        data = self._mapper.to_model(entity)
        self._validate_persistence_data(data)

        self._session.add(data.cart)
        self._session.flush()

        if data.items:
            self._session.add_all(data.items)
            self._session.flush()

        if data.modifiers:
            self._session.add_all(data.modifiers)
            self._session.flush()

    def update(self, entity: Cart) -> None:
        """Reconcilia el carrito y sus componentes por UUID."""

        model = self._get_model(
            entity.restaurant_id,
            entity.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError("Carrito", entity.id)

        data = self._mapper.to_model(entity)
        self._validate_persistence_data(data)

        existing_items = self._load_items(
            entity.restaurant_id,
            (entity.id,),
        )

        existing_modifiers = self._load_modifiers(
            entity.restaurant_id,
            tuple(item.id for item in existing_items),
        )

        self._validate_status_transition(
            model.status,
            entity.status,
        )

        self._validate_terminal_cart(
            model,
            data,
            existing_items,
            existing_modifiers,
        )

        current_items = {item.id: item for item in existing_items}

        current_modifiers = {modifier.id: modifier for modifier in existing_modifiers}

        desired_items = {item.id: item for item in data.items}

        desired_modifiers = {modifier.id: modifier for modifier in data.modifiers}

        # Validar identidad de los componentes existentes.
        for item_id in current_items.keys() & desired_items.keys():
            current = current_items[item_id]
            desired = desired_items[item_id]

            if current.product_id != desired.product_id:
                raise ValidationError(
                    "No se puede cambiar el producto de un registro existente."
                )

        for modifier_id in current_modifiers.keys() & desired_modifiers.keys():
            current = current_modifiers[modifier_id]
            desired = desired_modifiers[modifier_id]

            if (
                current.cart_item_id != desired.cart_item_id
                or current.modifier_id != desired.modifier_id
            ):
                raise ValidationError(
                    "No se puede cambiar la identidad de un adicional."
                )

        self._mapper.update_model(entity, model)

        # Eliminar primero los adicionales obsoletos.
        for modifier_id, modifier in current_modifiers.items():
            if modifier_id not in desired_modifiers:
                self._session.delete(modifier)

        self._session.flush()

        # Eliminar productos retirados del carrito.
        for item_id, item in current_items.items():
            if item_id not in desired_items:
                self._session.delete(item)

        self._session.flush()

        # Insertar o actualizar productos.
        for item_id, desired in desired_items.items():
            current = current_items.get(item_id)

            if current is None:
                self._session.add(desired)
            else:
                current.quantity = desired.quantity
                current.notes = desired.notes

        self._session.flush()

        # Insertar o actualizar adicionales.
        for modifier_id, desired in desired_modifiers.items():
            current = current_modifiers.get(modifier_id)

            if current is None:
                self._session.add(desired)
            else:
                current.quantity = desired.quantity

        self._session.flush()
