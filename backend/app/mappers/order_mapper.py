from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.domain.entities.order import (
    Order,
    OrderItem,
    OrderItemModifier,
    OrderStatusChange,
)
from app.domain.exceptions.validation import ValidationError
from app.domain.value_objects import Address, Money, PhoneNumber
from app.models.order import Order as OrderModel
from app.models.order import OrderItem as OrderItemModel
from app.models.order import OrderItemModifier as OrderItemModifierModel
from app.models.order import OrderStatusHistory as OrderStatusHistoryModel


@dataclass(slots=True)
class OrderPersistenceData:
    """Registros necesarios para persistir un pedido."""

    order: OrderModel
    items: list[OrderItemModel]
    modifiers: list[OrderItemModifierModel]
    history: list[OrderStatusHistoryModel]


class OrderItemModifierMapper:
    """Transformacion de adicionales historicos."""

    def to_domain(
        self,
        model: OrderItemModifierModel,
    ) -> OrderItemModifier:
        entity = OrderItemModifier(
            id=model.id,
            modifier_id=model.modifier_id,
            modifier_name=model.modifier_name,
            unit_price=Money(model.unit_price),
            quantity=model.quantity,
        )

        if entity.line_total.amount != model.line_total:
            raise ValidationError("El total historico del adicional no coincide.")

        return entity

    def to_model(
        self,
        entity: OrderItemModifier,
        *,
        restaurant_id: UUID,
        order_item_id: UUID,
    ) -> OrderItemModifierModel:
        return OrderItemModifierModel(
            id=entity.id,
            restaurant_id=restaurant_id,
            order_item_id=order_item_id,
            modifier_id=entity.modifier_id,
            modifier_name=entity.modifier_name,
            quantity=entity.quantity,
            unit_price=entity.unit_price.amount,
            line_total=entity.line_total.amount,
        )


class OrderItemMapper:
    """Transformacion de productos historicos."""

    def to_domain(
        self,
        model: OrderItemModel,
        modifiers: tuple[OrderItemModifier, ...] = (),
    ) -> OrderItem:
        entity = OrderItem(
            id=model.id,
            product_id=model.product_id,
            product_name=model.product_name,
            unit_price=Money(model.unit_price),
            quantity=model.quantity,
            modifiers=modifiers,
            notes=model.notes,
        )

        if (
            entity.modifiers_total.amount != model.modifiers_total
            or entity.line_total.amount != model.line_total
        ):
            raise ValidationError("Los totales historicos del producto no coinciden.")

        return entity

    def to_model(
        self,
        entity: OrderItem,
        *,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> OrderItemModel:
        return OrderItemModel(
            id=entity.id,
            restaurant_id=restaurant_id,
            order_id=order_id,
            product_id=entity.product_id,
            product_name=entity.product_name,
            quantity=entity.quantity,
            unit_price=entity.unit_price.amount,
            modifiers_total=entity.modifiers_total.amount,
            line_total=entity.line_total.amount,
            notes=entity.notes,
        )


class OrderStatusHistoryMapper:
    """Transformacion del historial de estados."""

    def to_domain(
        self,
        model: OrderStatusHistoryModel,
    ) -> OrderStatusChange:
        if model.created_at.utcoffset() is None:
            raise ValidationError("La fecha del historial requiere zona horaria.")

        return OrderStatusChange(
            previous_status=model.previous_status,
            new_status=model.new_status,
            actor_type=model.actor_type,
            source=model.source,
            changed_by_user_id=model.changed_by_user_id,
            reason=model.reason,
            created_at=model.created_at,
        )

    def to_model(
        self,
        entity: OrderStatusChange,
        *,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> OrderStatusHistoryModel:
        if entity.created_at.utcoffset() is None:
            raise ValidationError("La fecha del historial requiere zona horaria.")

        return OrderStatusHistoryModel(
            id=uuid4(),
            restaurant_id=restaurant_id,
            order_id=order_id,
            previous_status=entity.previous_status,
            new_status=entity.new_status,
            actor_type=entity.actor_type,
            source=entity.source,
            changed_by_user_id=entity.changed_by_user_id,
            reason=entity.reason,
            created_at=entity.created_at,
        )


class OrderMapper:
    """Transformacion del agregado completo del pedido."""

    def __init__(self) -> None:
        self._item_mapper = OrderItemMapper()
        self._modifier_mapper = OrderItemModifierMapper()
        self._history_mapper = OrderStatusHistoryMapper()

    @staticmethod
    def _get_address(model: OrderModel) -> Address | None:
        if model.delivery_address is None:
            if any(
                value is not None
                for value in (
                    model.delivery_neighborhood,
                    model.delivery_city,
                    model.delivery_instructions,
                )
            ):
                raise ValidationError("La informacion de domicilio esta incompleta.")

            return None

        if not model.delivery_neighborhood or not model.delivery_city:
            raise ValidationError("El domicilio requiere barrio y ciudad.")

        return Address(
            address=model.delivery_address,
            neighborhood=model.delivery_neighborhood,
            city=model.delivery_city,
            instructions=model.delivery_instructions,
        )

    def to_domain(
        self,
        model: OrderModel,
        *,
        items: Sequence[OrderItemModel],
        modifiers: Sequence[OrderItemModifierModel],
        history: Sequence[OrderStatusHistoryModel],
    ) -> Order:
        if model.currency != "COP":
            raise ValidationError("La moneda del pedido no es compatible.")

        items_by_id = {item.id: item for item in items}

        if len(items_by_id) != len(items):
            raise ValidationError("Existen productos duplicados.")

        for item in items:
            if item.restaurant_id != model.restaurant_id or item.order_id != model.id:
                raise ValidationError("El producto no pertenece al pedido.")

        modifiers_by_item: dict[UUID, list[OrderItemModifier]] = {}

        modifier_ids: set[UUID] = set()

        for modifier in modifiers:
            if (
                modifier.restaurant_id != model.restaurant_id
                or modifier.order_item_id not in items_by_id
            ):
                raise ValidationError("El adicional no pertenece al pedido.")

            if modifier.id in modifier_ids:
                raise ValidationError("Existen adicionales duplicados.")

            modifier_ids.add(modifier.id)

            modifiers_by_item.setdefault(
                modifier.order_item_id,
                [],
            ).append(self._modifier_mapper.to_domain(modifier))

        domain_items = tuple(
            self._item_mapper.to_domain(
                item,
                tuple(modifiers_by_item.get(item.id, [])),
            )
            for item in items
        )

        domain_history = self._restore_history(
            model,
            history,
        )

        entity = Order(
            id=model.id,
            restaurant_id=model.restaurant_id,
            customer_id=model.customer_id,
            cart_id=model.cart_id,
            order_number=model.order_number,
            customer_name=model.customer_name,
            customer_phone=PhoneNumber(model.customer_phone),
            sales_channel=model.sales_channel,
            fulfillment_type=model.fulfillment_type,
            delivery_address=self._get_address(model),
            delivery_fee=Money(model.delivery_fee),
            discount=Money(model.discount),
            status=model.status,
            notes=model.notes,
            accepted_at=model.accepted_at,
            preparing_at=model.preparing_at,
            ready_at=model.ready_at,
            dispatched_at=model.dispatched_at,
            delivered_at=model.delivered_at,
            cancelled_at=model.cancelled_at,
            cancellation_reason=model.cancellation_reason,
            _items=domain_items,
            _history=domain_history,
        )

        if (
            entity.subtotal.amount != model.subtotal
            or entity.total.amount != model.total
        ):
            raise ValidationError("Los totales historicos del pedido no coinciden.")

        return entity

    def _restore_history(
        self,
        model: OrderModel,
        history: Sequence[OrderStatusHistoryModel],
    ) -> list[OrderStatusChange]:
        history_ids: set[UUID] = set()
        changes = []

        for record in history:
            if (
                record.restaurant_id != model.restaurant_id
                or record.order_id != model.id
            ):
                raise ValidationError("El historial no pertenece al pedido.")

            if record.id in history_ids:
                raise ValidationError("Existen registros de historial duplicados.")

            history_ids.add(record.id)

            changes.append(self._history_mapper.to_domain(record))

        return sorted(
            changes,
            key=lambda change: change.created_at,
        )

    def to_model(
        self,
        entity: Order,
    ) -> OrderPersistenceData:
        address = entity.delivery_address

        model = OrderModel(
            id=entity.id,
            restaurant_id=entity.restaurant_id,
            customer_id=entity.customer_id,
            cart_id=entity.cart_id,
            order_number=entity.order_number,
            customer_name=entity.customer_name,
            customer_phone=entity.customer_phone.value,
            sales_channel=entity.sales_channel,
            fulfillment_type=entity.fulfillment_type,
            delivery_address=address.address if address else None,
            delivery_neighborhood=(address.neighborhood if address else None),
            delivery_city=address.city if address else None,
            delivery_instructions=(address.instructions if address else None),
            currency=entity.total.currency,
            subtotal=entity.subtotal.amount,
            delivery_fee=entity.delivery_fee.amount,
            discount=entity.discount.amount,
            total=entity.total.amount,
            notes=entity.notes,
        )

        self.update_model(entity, model)

        items = []
        modifiers = []

        for item in entity.items:
            items.append(
                self._item_mapper.to_model(
                    item,
                    restaurant_id=entity.restaurant_id,
                    order_id=entity.id,
                )
            )

            for modifier in item.modifiers:
                modifiers.append(
                    self._modifier_mapper.to_model(
                        modifier,
                        restaurant_id=entity.restaurant_id,
                        order_item_id=item.id,
                    )
                )

        return OrderPersistenceData(
            order=model,
            items=items,
            modifiers=modifiers,
            history=self.new_history_records(
                entity,
                existing_history=(),
            ),
        )

    def update_model(
        self,
        entity: Order,
        model: OrderModel,
    ) -> OrderModel:
        if (
            entity.id != model.id
            or entity.restaurant_id != model.restaurant_id
            or entity.customer_id != model.customer_id
            or entity.cart_id != model.cart_id
            or entity.order_number != model.order_number
        ):
            raise ValidationError("La identidad del pedido no coincide.")

        if (
            entity.subtotal.amount != model.subtotal
            or entity.total.amount != model.total
            or entity.delivery_fee.amount != model.delivery_fee
            or entity.discount.amount != model.discount
            or entity.total.currency != model.currency
        ):
            raise ValidationError("No se pueden modificar los valores historicos.")

        model.status = entity.status
        model.accepted_at = entity.accepted_at
        model.preparing_at = entity.preparing_at
        model.ready_at = entity.ready_at
        model.dispatched_at = entity.dispatched_at
        model.delivered_at = entity.delivered_at
        model.cancelled_at = entity.cancelled_at
        model.cancellation_reason = entity.cancellation_reason

        return model

    def new_history_records(
        self,
        entity: Order,
        *,
        existing_history: Sequence[OrderStatusHistoryModel],
    ) -> list[OrderStatusHistoryModel]:
        """Genera solamente los cambios aun no persistidos."""

        changes = self._restore_history(
            OrderModel(
                id=entity.id,
                restaurant_id=entity.restaurant_id,
            ),
            existing_history,
        )

        persisted_count = len(changes)

        if tuple(changes) != entity.history[:persisted_count]:
            raise ValidationError("No se puede modificar el historial existente.")

        return [
            self._history_mapper.to_model(
                change,
                restaurant_id=entity.restaurant_id,
                order_id=entity.id,
            )
            for change in entity.history[persisted_count:]
        ]
