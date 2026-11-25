from collections import defaultdict
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities.payment import (
    Payment,
    PaymentMethod,
    PaymentRefund,
)
from app.domain.enums.payment_status import PaymentStatus
from app.domain.enums.refund_status import RefundStatus
from app.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.domain.interfaces.payment_repository import PaymentRepository
from app.mappers.payment_mapper import (
    PaymentMapper,
    PaymentMethodMapper,
    PaymentRefundMapper,
)
from app.models.order import Order as OrderModel
from app.models.payment import Payment as PaymentModel
from app.models.payment import PaymentMethod as PaymentMethodModel
from app.models.payment import PaymentRefund as PaymentRefundModel


class SQLAlchemyPaymentRepository(PaymentRepository):
    """Repositorio de persistencia financiera."""

    def __init__(
        self,
        session: Session,
        mapper: PaymentMapper | None = None,
        method_mapper: PaymentMethodMapper | None = None,
        refund_mapper: PaymentRefundMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper or PaymentMapper()
        self._method_mapper = method_mapper or PaymentMethodMapper()
        self._refund_mapper = refund_mapper or PaymentRefundMapper()

    def _flush(self) -> None:
        """Traduce conflictos de unicidad financiera."""

        try:
            self._session.flush()
        except IntegrityError as error:
            diagnostic = getattr(error.orig, "diag", None)
            constraint = getattr(
                diagnostic,
                "constraint_name",
                None,
            )

            conflicts = {
                "uq_payments_idempotency_key": (
                    "PAYMENT_IDEMPOTENCY_CONFLICT",
                    "La solicitud de pago ya fue registrada.",
                ),
                "uq_payment_refunds_idempotency_key": (
                    "REFUND_IDEMPOTENCY_CONFLICT",
                    "La solicitud de devolucion ya fue registrada.",
                ),
                "uq_payment_methods_restaurant_code": (
                    "PAYMENT_METHOD_CODE_CONFLICT",
                    "El codigo del metodo de pago ya existe.",
                ),
            }

            if constraint not in conflicts:
                raise

            code, message = conflicts[constraint]

            raise ConflictError(
                message,
                code=code,
            ) from error

    @staticmethod
    def _validate_key(key: str) -> None:
        if not isinstance(key, str) or not key.strip() or len(key) > 150:
            raise ValidationError(
                "Clave de idempotencia invalida.",
                field="idempotency_key",
            )

    @staticmethod
    def _base_statement(restaurant_id: UUID):
        return select(PaymentModel).where(
            PaymentModel.restaurant_id == restaurant_id,
        )

    @staticmethod
    def _apply_lock(statement, for_update: bool):
        statement = statement.execution_options(
            populate_existing=True,
        )

        if for_update:
            statement = statement.with_for_update()

        return statement

    def _get_model(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
        *,
        for_update: bool = False,
    ) -> PaymentModel | None:
        statement = self._base_statement(
            restaurant_id,
        ).where(
            PaymentModel.id == entity_id,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        return self._session.scalars(
            statement,
        ).one_or_none()

    def _load_refunds(
        self,
        restaurant_id: UUID,
        payment_ids: Sequence[UUID],
    ) -> list[PaymentRefundModel]:
        if not payment_ids:
            return []

        statement = (
            select(PaymentRefundModel)
            .where(
                PaymentRefundModel.restaurant_id == restaurant_id,
                PaymentRefundModel.payment_id.in_(payment_ids),
            )
            .order_by(
                PaymentRefundModel.created_at.asc(),
                PaymentRefundModel.id.asc(),
            )
            .execution_options(populate_existing=True)
        )

        return list(self._session.scalars(statement).all())

    def _hydrate_many(
        self,
        restaurant_id: UUID,
        models: Sequence[PaymentModel],
    ) -> list[Payment]:
        if not models:
            return []

        refunds = self._load_refunds(
            restaurant_id,
            [model.id for model in models],
        )

        grouped = defaultdict(list)

        for refund in refunds:
            grouped[refund.payment_id].append(refund)

        return [
            self._mapper.to_domain(
                model,
                refunds=grouped[model.id],
            )
            for model in models
        ]

    def _hydrate_one(
        self,
        restaurant_id: UUID,
        model: PaymentModel | None,
    ) -> Payment | None:
        if model is None:
            return None

        return self._hydrate_many(
            restaurant_id,
            [model],
        )[0]

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Payment | None:
        model = self._get_model(
            restaurant_id,
            entity_id,
        )

        return self._hydrate_one(
            restaurant_id,
            model,
        )

    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> Payment | None:
        model = self._get_model(
            restaurant_id,
            entity_id,
            for_update=True,
        )

        return self._hydrate_one(
            restaurant_id,
            model,
        )

    def get_by_idempotency_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> Payment | None:
        self._validate_key(idempotency_key)

        statement = (
            self._base_statement(restaurant_id)
            .where(
                PaymentModel.idempotency_key == idempotency_key,
            )
            .execution_options(populate_existing=True)
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        return self._hydrate_one(
            restaurant_id,
            model,
        )

    def lock_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
    ) -> None:
        """Bloquea el pedido para coordinar operaciones financieras."""

        statement = (
            select(OrderModel.id)
            .where(
                OrderModel.restaurant_id == restaurant_id,
                OrderModel.id == order_id,
            )
            .with_for_update()
        )

        result = self._session.scalars(
            statement,
        ).one_or_none()

        if result is None:
            raise NotFoundError(
                "Order",
                order_id,
            )

    def list_by_order(
        self,
        restaurant_id: UUID,
        order_id: UUID,
        *,
        for_update: bool = False,
    ) -> list[Payment]:
        statement = (
            self._base_statement(restaurant_id)
            .where(PaymentModel.order_id == order_id)
            .order_by(PaymentModel.id.asc())
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        models = self._session.scalars(
            statement,
        ).all()

        return self._hydrate_many(
            restaurant_id,
            models,
        )

    def get_by_refund_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> PaymentRefund | None:
        self._validate_key(idempotency_key)

        statement = (
            select(PaymentRefundModel)
            .where(
                PaymentRefundModel.restaurant_id == restaurant_id,
                PaymentRefundModel.idempotency_key == idempotency_key,
            )
            .execution_options(populate_existing=True)
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._refund_mapper.to_domain(model)

    @staticmethod
    def _validate_method_code(code: str) -> str:
        if not isinstance(code, str):
            raise ValidationError(
                "Codigo de metodo de pago invalido.",
                field="code",
            )

        normalized = code.strip().lower()

        if not normalized or len(normalized) > 50:
            raise ValidationError(
                "Codigo de metodo de pago invalido.",
                field="code",
            )

        return normalized

    @staticmethod
    def _method_statement(restaurant_id: UUID):
        return select(PaymentMethodModel).where(
            PaymentMethodModel.restaurant_id == restaurant_id,
        )

    def _get_method_model(
        self,
        restaurant_id: UUID,
        payment_method_id: UUID,
        *,
        for_update: bool = False,
    ) -> PaymentMethodModel | None:
        statement = self._method_statement(
            restaurant_id,
        ).where(
            PaymentMethodModel.id == payment_method_id,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        return self._session.scalars(
            statement,
        ).one_or_none()

    def get_payment_method(
        self,
        restaurant_id: UUID,
        payment_method_id: UUID,
    ) -> PaymentMethod | None:
        model = self._get_method_model(
            restaurant_id,
            payment_method_id,
        )

        if model is None:
            return None

        return self._method_mapper.to_domain(model)

    def get_method_by_code(
        self,
        restaurant_id: UUID,
        code: str,
    ) -> PaymentMethod | None:
        normalized = self._validate_method_code(code)

        statement = (
            self._method_statement(restaurant_id)
            .where(PaymentMethodModel.code == normalized)
            .execution_options(populate_existing=True)
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._method_mapper.to_domain(model)

    def list_payment_methods(
        self,
        restaurant_id: UUID,
        *,
        active_only: bool = True,
    ) -> list[PaymentMethod]:
        statement = self._method_statement(
            restaurant_id,
        )

        if active_only:
            statement = statement.where(
                PaymentMethodModel.active.is_(True),
            )

        statement = statement.order_by(
            PaymentMethodModel.name.asc(),
            PaymentMethodModel.id.asc(),
        ).execution_options(populate_existing=True)

        models = self._session.scalars(
            statement,
        ).all()

        return [self._method_mapper.to_domain(model) for model in models]

    def add_payment_method(
        self,
        entity: PaymentMethod,
    ) -> None:
        normalized = self._validate_method_code(
            entity.code,
        )

        model = self._method_mapper.to_model(entity)
        model.code = normalized

        self._session.add(model)
        self._flush()

    def update_payment_method(
        self,
        entity: PaymentMethod,
    ) -> None:
        model = self._get_method_model(
            entity.restaurant_id,
            entity.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError(
                "PaymentMethod",
                entity.id,
            )

        normalized = self._validate_method_code(
            entity.code,
        )

        if normalized != model.code:
            raise ValidationError(
                "No se puede modificar el codigo del metodo.",
                field="code",
            )

        self._method_mapper.update_model(
            entity,
            model,
        )

        model.code = normalized

        self._flush()

    def _validate_payment(self, entity: Payment):
        if not isinstance(entity.status, PaymentStatus):
            raise ValidationError(
                "Estado de pago invalido.",
                field="status",
            )

        self._validate_key(entity.idempotency_key)

        data = self._mapper.to_model(entity)

        self._mapper.to_domain(
            data.payment,
            refunds=data.refunds,
        )

        return data

    def add(self, entity: Payment) -> None:
        """Registra un nuevo pago pendiente."""

        if entity.status is not PaymentStatus.PENDING:
            raise ValidationError(
                "Un pago nuevo debe estar pendiente.",
                field="status",
            )

        if entity.refunds:
            raise ValidationError(
                "Un pago nuevo no admite devoluciones.",
                field="refunds",
            )

        data = self._validate_payment(entity)

        self._session.add(data.payment)
        self._flush()

    def _prepare_refund_changes(
        self,
        entity: Payment,
        current: Payment,
        existing_models: list[PaymentRefundModel],
    ):
        existing = {refund.id: refund for refund in existing_models}

        desired = {refund.id: refund for refund in entity.refunds}

        if len(desired) != len(entity.refunds):
            raise ValidationError(
                "Existen devoluciones duplicadas.",
                field="refunds",
            )

        if not existing.keys() <= desired.keys():
            raise ConflictError(
                "No se pueden eliminar devoluciones existentes.",
                code="REFUND_HISTORY_CONFLICT",
            )

        new_records = []
        updated_records = []

        for refund_id, refund in desired.items():
            self._validate_key(refund.idempotency_key)

            if not isinstance(refund.status, RefundStatus):
                raise ValidationError(
                    "Estado de devolucion invalido.",
                    field="status",
                )

            if refund_id not in existing:
                if not current.has_received_funds:
                    raise ConflictError(
                        "El pago debe estar confirmado.",
                        code="PAYMENT_NOT_CONFIRMED",
                    )

                if refund.status is not RefundStatus.PENDING:
                    raise ValidationError(
                        "Una devolucion nueva debe estar pendiente.",
                        field="status",
                    )

                new_records.append(self._refund_mapper.to_model(refund))

                continue

            model = existing[refund_id]

            candidate = self._refund_mapper.to_model(
                self._refund_mapper.to_domain(model)
            )

            self._refund_mapper.update_model(
                refund,
                candidate,
            )

            updated_records.append((model, candidate))

        return new_records, updated_records

    def update(self, entity: Payment) -> None:
        """Actualiza pagos y devoluciones sin eliminar historial."""

        model = self._get_model(
            entity.restaurant_id,
            entity.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError(
                "Payment",
                entity.id,
            )

        existing_refunds = self._load_refunds(
            entity.restaurant_id,
            [entity.id],
        )

        current = self._mapper.to_domain(
            model,
            refunds=existing_refunds,
        )

        self._validate_payment(entity)

        new_records, updated_records = self._prepare_refund_changes(
            entity,
            current,
            existing_refunds,
        )

        self._mapper.update_model(
            entity,
            model,
        )

        for refund_model, candidate in updated_records:
            refund_model.status = candidate.status
            refund_model.transaction_reference = candidate.transaction_reference
            refund_model.confirmed_at = candidate.confirmed_at

        if new_records:
            self._session.add_all(new_records)

        self._flush()
