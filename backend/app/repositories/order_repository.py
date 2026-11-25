from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.domain.entities.order import Order
from app.domain.enums.order_status import OrderStatus
from app.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.domain.interfaces.order_repository import OrderRepository
from app.mappers.order_mapper import OrderMapper, OrderStatusHistoryMapper
from app.models.order import Order as OrderModel
from app.models.order import OrderItem as OrderItemModel
from app.models.order import OrderItemModifier as OrderItemModifierModel
from app.models.order import OrderStatusHistory as OrderStatusHistoryModel


class SQLAlchemyOrderRepository(OrderRepository):
    """Repositorio de persistencia de pedidos."""

    def __init__(
        self,
        session: Session,
        mapper: OrderMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper or OrderMapper()

    @staticmethod
    def _validate_pagination(
        limit: int,
        offset: int,
    ) -> None:
        if type(limit) is not int or not 1 <= limit <= 500:
            raise ValidationError(
                "El limite debe estar entre 1 y 500.",
                field="limit",
            )

        if type(offset) is not int or offset < 0:
            raise ValidationError(
                "El desplazamiento debe ser mayor o igual a cero.",
                field="offset",
            )

    @staticmethod
    def _validate_status(status: OrderStatus) -> None:
        if not isinstance(status, OrderStatus):
            raise ValidationError(
                "Estado del pedido invalido.",
                field="status",
            )

    @staticmethod
    def _validate_date_range(
        created_from: datetime | None,
        created_until: datetime | None,
    ) -> None:
        for field, value in (
            ("created_from", created_from),
            ("created_until", created_until),
        ):
            if value is not None and (
                not isinstance(value, datetime) or value.utcoffset() is None
            ):
                raise ValidationError(
                    "La fecha requiere zona horaria.",
                    field=field,
                )

        if (
            created_from is not None
            and created_until is not None
            and created_from >= created_until
        ):
            raise ValidationError("El rango de fechas es invalido.")

    @staticmethod
    def _base_statement(restaurant_id: UUID):
        return select(OrderModel).where(OrderModel.restaurant_id == restaurant_id)

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
        *,
        for_update: bool = False,
    ) -> OrderModel | None:
        statement = self._base_statement(restaurant_id).where(
            OrderModel.id == entity_id
        )

        if for_update:
            statement = statement.with_for_update().execution_options(
                populate_existing=True
            )

        return self._session.scalars(statement).one_or_none()

    def _hydrate(
        self,
        restaurant_id: UUID,
        models: Sequence[OrderModel],
    ) -> list[Order]:
        if not models:
            return []

        order_ids = [model.id for model in models]

        items = self._session.scalars(
            select(OrderItemModel)
            .where(
                OrderItemModel.restaurant_id == restaurant_id,
                OrderItemModel.order_id.in_(order_ids),
            )
            .order_by(OrderItemModel.id)
            .execution_options(populate_existing=True)
        ).all()

        item_ids = [item.id for item in items]

        modifiers = []

        if item_ids:
            modifiers = self._session.scalars(
                select(OrderItemModifierModel)
                .where(
                    OrderItemModifierModel.restaurant_id == restaurant_id,
                    OrderItemModifierModel.order_item_id.in_(item_ids),
                )
                .order_by(OrderItemModifierModel.id)
                .execution_options(populate_existing=True)
            ).all()

        history = self._session.scalars(
            select(OrderStatusHistoryModel)
            .where(
                OrderStatusHistoryModel.restaurant_id == restaurant_id,
                OrderStatusHistoryModel.order_id.in_(order_ids),
            )
            .order_by(
                OrderStatusHistoryModel.created_at,
                OrderStatusHistoryModel.id,
            )
            .execution_options(populate_existing=True)
        ).all()

        items_by_order = defaultdict(list)
        modifiers_by_item = defaultdict(list)
        history_by_order = defaultdict(list)

        for item in items:
            items_by_order[item.order_id].append(item)

        for modifier in modifiers:
            modifiers_by_item[modifier.order_item_id].append(modifier)

        for record in history:
            history_by_order[record.order_id].append(record)

        result = []

        for model in models:
            order_items = items_by_order[model.id]

            order_modifiers = [
                modifier
                for item in order_items
                for modifier in modifiers_by_item[item.id]
            ]

            result.append(
                self._mapper.to_domain(
                    model,
                    items=order_items,
                    modifiers=order_modifiers,
                    history=history_by_order[model.id],
                )
            )

        return result

    def _hydrate_one(
        self,
        restaurant_id: UUID,
        model: OrderModel | None,
    ) -> Order | None:
        if model is None:
            return None

        return self._hydrate(
            restaurant_id,
            [model],
        )[0]

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Order | None:
        return self._hydrate_one(
            restaurant_id,
            self._get_model(restaurant_id, entity_id),
        )

    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Order | None:
        return self._hydrate_one(
            restaurant_id,
            self._get_model(
                restaurant_id,
                entity_id,
                for_update=True,
            ),
        )

    def get_by_number(
        self,
        restaurant_id: UUID,
        order_number: str,
    ) -> Order | None:
        if (
            not isinstance(order_number, str)
            or not order_number.strip()
            or len(order_number) > 40
        ):
            raise ValidationError(
                "Numero de pedido invalido.",
                field="order_number",
            )

        statement = self._base_statement(restaurant_id).where(
            OrderModel.order_number == order_number
        )

        model = self._session.scalars(statement).one_or_none()

        return self._hydrate_one(
            restaurant_id,
            model,
        )

    def get_by_cart(
        self,
        restaurant_id: UUID,
        cart_id: UUID,
    ) -> Order | None:
        statement = self._base_statement(restaurant_id).where(
            OrderModel.cart_id == cart_id
        )

        model = self._session.scalars(statement).one_or_none()

        return self._hydrate_one(
            restaurant_id,
            model,
        )

    def _list_orders(
        self,
        restaurant_id: UUID,
        statement,
        *,
        limit: int,
        offset: int,
    ) -> list[Order]:
        models = self._session.scalars(
            statement.order_by(
                OrderModel.created_at.desc(),
                OrderModel.id.desc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()

        return self._hydrate(
            restaurant_id,
            models,
        )

    def list_by_customer(
        self,
        restaurant_id: UUID,
        customer_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        self._validate_pagination(limit, offset)

        statement = self._base_statement(restaurant_id).where(
            OrderModel.customer_id == customer_id
        )

        return self._list_orders(
            restaurant_id,
            statement,
            limit=limit,
            offset=offset,
        )

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        status: OrderStatus | None = None,
        created_from: datetime | None = None,
        created_until: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Order]:
        self._validate_pagination(limit, offset)

        self._validate_date_range(
            created_from,
            created_until,
        )

        statement = self._base_statement(restaurant_id)

        if status is not None:
            self._validate_status(status)
            statement = statement.where(OrderModel.status == status)

        if created_from is not None:
            statement = statement.where(OrderModel.created_at >= created_from)

        if created_until is not None:
            statement = statement.where(OrderModel.created_at < created_until)

        return self._list_orders(
            restaurant_id,
            statement,
            limit=limit,
            offset=offset,
        )

    def count_by_status(
        self,
        restaurant_id: UUID,
        status: OrderStatus,
    ) -> int:
        self._validate_status(status)

        statement = select(func.count(OrderModel.id)).where(
            OrderModel.restaurant_id == restaurant_id,
            OrderModel.status == status,
        )

        return self._session.execute(statement).scalar_one()

    def add(self, entity: Order) -> None:
        """Persiste un pedido nuevo y sus componentes."""

        if entity.status is not OrderStatus.PENDING:
            raise ValidationError(
                "Un pedido nuevo debe estar pendiente.",
                field="status",
            )

        if (
            len(entity.history) != 1
            or entity.history[0].previous_status is not None
            or entity.history[0].new_status is not OrderStatus.PENDING
        ):
            raise ValidationError(
                "El pedido requiere un historial inicial valido.",
                field="history",
            )

        data = self._mapper.to_model(entity)

        if not data.items:
            raise ValidationError(
                "El pedido debe contener productos.",
                field="items",
            )

        item_ids = [item.id for item in data.items]

        if len(item_ids) != len(set(item_ids)):
            raise ValidationError(
                "Existen productos duplicados.",
                field="items",
            )

        modifier_ids = [modifier.id for modifier in data.modifiers]

        if len(modifier_ids) != len(set(modifier_ids)):
            raise ValidationError(
                "Existen adicionales duplicados.",
                field="modifiers",
            )

        self._session.add(data.order)
        self._session.flush()

        self._session.add_all(data.items)
        self._session.flush()

        if data.modifiers:
            self._session.add_all(data.modifiers)
            self._session.flush()

        self._session.add_all(data.history)
        self._session.flush()

    @staticmethod
    def _validate_historical_snapshot(
        current: Order,
        desired: Order,
    ) -> None:
        immutable_fields = (
            "id",
            "restaurant_id",
            "customer_id",
            "cart_id",
            "order_number",
            "customer_name",
            "customer_phone",
            "sales_channel",
            "fulfillment_type",
            "delivery_address",
            "delivery_fee",
            "discount",
            "subtotal",
            "total",
            "notes",
        )

        for field in immutable_fields:
            if getattr(current, field) != getattr(desired, field):
                raise ConflictError(
                    "No se puede modificar la informacion historica.",
                    code="ORDER_SNAPSHOT_IMMUTABLE",
                    details={"field": field},
                )

        current_items = {item.id: item for item in current.items}

        desired_items = {item.id: item for item in desired.items}

        if (
            len(desired_items) != len(desired.items)
            or current_items.keys() != desired_items.keys()
        ):
            raise ConflictError(
                "No se pueden agregar o eliminar productos.",
                code="ORDER_SNAPSHOT_IMMUTABLE",
            )

        for item_id, current_item in current_items.items():
            desired_item = desired_items[item_id]

            current_modifiers = {
                modifier.id: modifier for modifier in current_item.modifiers
            }

            desired_modifiers = {
                modifier.id: modifier for modifier in desired_item.modifiers
            }

            item_fields = (
                "product_id",
                "product_name",
                "unit_price",
                "quantity",
                "notes",
            )

            if any(
                getattr(current_item, field) != getattr(desired_item, field)
                for field in item_fields
            ):
                raise ConflictError(
                    "No se puede modificar un producto historico.",
                    code="ORDER_SNAPSHOT_IMMUTABLE",
                )

            if (
                len(desired_modifiers) != len(desired_item.modifiers)
                or current_modifiers != desired_modifiers
            ):
                raise ConflictError(
                    "No se pueden modificar adicionales historicos.",
                    code="ORDER_SNAPSHOT_IMMUTABLE",
                )

    @staticmethod
    def _validate_history_transition(
        current: Order,
        desired: Order,
    ) -> None:
        persisted_count = len(current.history)

        if current.history != desired.history[:persisted_count]:
            raise ConflictError(
                "El historial existente fue modificado o esta desactualizado.",
                code="ORDER_HISTORY_CONFLICT",
            )

        if not current.history:
            raise ConflictError(
                "El pedido no contiene historial inicial.",
                code="ORDER_HISTORY_CONFLICT",
            )

        if current.history[-1].new_status != current.status:
            raise ConflictError(
                "El historial persistido no coincide con el estado.",
                code="ORDER_HISTORY_CONFLICT",
            )

        timestamps = {
            OrderStatus.ACCEPTED: "accepted_at",
            OrderStatus.PREPARING: "preparing_at",
            OrderStatus.READY: "ready_at",
            OrderStatus.DISPATCHED: "dispatched_at",
            OrderStatus.DELIVERED: "delivered_at",
            OrderStatus.CANCELLED: "cancelled_at",
        }

        expected = {field: getattr(current, field) for field in timestamps.values()}

        expected["cancellation_reason"] = current.cancellation_reason

        last_date = current.history[-1].created_at

        for change in desired.history[persisted_count:]:
            if (
                not isinstance(change.new_status, OrderStatus)
                or change.previous_status != current.status
                or change.new_status not in current.allowed_transitions()
            ):
                raise ConflictError(
                    "La transicion del historial no es valida.",
                    code="ORDER_INVALID_TRANSITION",
                )

            if change.created_at.utcoffset() is None or change.created_at <= last_date:
                raise ConflictError(
                    "La fecha del historial no es valida.",
                    code="ORDER_HISTORY_DATE_CONFLICT",
                )

            if change.actor_type == "customer" and (
                change.new_status != OrderStatus.CANCELLED
                or not current.can_customer_cancel
            ):
                raise ConflictError(
                    "El cliente no puede realizar esta transicion.",
                    code="CUSTOMER_TRANSITION_NOT_ALLOWED",
                )

            if change.new_status in {
                OrderStatus.CANCELLED,
                OrderStatus.REJECTED,
            } and (not isinstance(change.reason, str) or not change.reason.strip()):
                raise ValidationError(
                    "Debe indicar el motivo.",
                    field="reason",
                )

            field = timestamps.get(change.new_status)

            if field is not None:
                expected[field] = change.created_at

            if change.new_status == OrderStatus.CANCELLED:
                expected["cancellation_reason"] = change.reason

            current.status = change.new_status
            last_date = change.created_at

        if desired.status != current.status:
            raise ConflictError(
                "El cambio de estado requiere un registro de historial.",
                code="ORDER_HISTORY_REQUIRED",
            )

        if any(getattr(desired, field) != value for field, value in expected.items()):
            raise ConflictError(
                "Las fechas no coinciden con el historial.",
                code="ORDER_HISTORY_REQUIRED",
            )

    def update(self, entity: Order) -> None:
        """Actualiza un pedido preservando su informacion historica."""

        model = self._get_model(
            entity.restaurant_id,
            entity.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError("Order", entity.id)

        current = self._hydrate_one(
            entity.restaurant_id,
            model,
        )

        self._validate_historical_snapshot(
            current,
            entity,
        )

        persisted_count = len(current.history)

        self._validate_history_transition(
            current,
            entity,
        )

        history_mapper = OrderStatusHistoryMapper()

        new_records = [
            history_mapper.to_model(
                change,
                restaurant_id=entity.restaurant_id,
                order_id=entity.id,
            )
            for change in entity.history[persisted_count:]
        ]

        self._mapper.update_model(entity, model)
        self._session.flush()

        if new_records:
            self._session.add_all(new_records)
            self._session.flush()
