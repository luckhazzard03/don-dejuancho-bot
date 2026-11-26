from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.entities.event import (
    AutomationEvent,
    MessageEvent,
    NotificationDelivery,
)
from app.domain.enums.event_status import EventStatus
from app.domain.enums.notification_status import NotificationStatus
from app.domain.exceptions import (
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.domain.interfaces.event_repository import EventRepository
from app.integrations.whatsapp_receipt import WhatsAppReceipt
from app.mappers.event_mapper import (
    AutomationEventMapper,
    EventMappingValidator,
    MessageEventMapper,
    NotificationDeliveryMapper,
)
from app.models.event import AutomationEvent as AutomationEventModel
from app.models.event import MessageEvent as MessageEventModel
from app.models.event import NotificationDelivery as NotificationDeliveryModel
from app.services.delivery_status_policy import DeliveryStatusPolicy


class SQLAlchemyEventRepository(EventRepository):
    """Persistencia de eventos y notificaciones."""

    def __init__(
        self,
        session: Session,
        message_mapper: MessageEventMapper | None = None,
        automation_mapper: AutomationEventMapper | None = None,
        notification_mapper: NotificationDeliveryMapper | None = None,
    ) -> None:
        self._session = session
        self._message_mapper = message_mapper or MessageEventMapper()
        self._automation_mapper = automation_mapper or AutomationEventMapper()
        self._notification_mapper = notification_mapper or NotificationDeliveryMapper()

    @staticmethod
    def _base_statement(model, restaurant_id: UUID):
        return select(model).where(
            model.restaurant_id == restaurant_id,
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
        model,
        restaurant_id: UUID,
        entity_id: UUID,
        *,
        for_update: bool = False,
    ):
        statement = self._base_statement(
            model,
            restaurant_id,
        ).where(
            model.id == entity_id,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        return self._session.scalars(
            statement,
        ).one_or_none()

    def _flush(self) -> None:
        try:
            self._session.flush()

        except IntegrityError as error:
            diagnostic = getattr(
                error.orig,
                "diag",
                None,
            )

            constraint = getattr(
                diagnostic,
                "constraint_name",
                None,
            )

            if constraint == "uq_message_events_provider_id":
                raise ConflictError(
                    "El mensaje del proveedor ya fue registrado.",
                    code="MESSAGE_PROVIDER_ID_CONFLICT",
                ) from error

            if constraint == "uq_automation_events_idempotency":
                raise ConflictError(
                    "El evento de automatizacion ya fue registrado.",
                    code="AUTOMATION_IDEMPOTENCY_CONFLICT",
                ) from error

            if constraint == "uq_notification_deliveries_idempotency":
                raise ConflictError(
                    "La notificacion ya fue registrada.",
                    code="NOTIFICATION_IDEMPOTENCY_CONFLICT",
                ) from error

            if constraint == "uq_notification_deliveries_provider_id":
                raise ConflictError(
                    "El identificador del proveedor ya fue registrado.",
                    code="NOTIFICATION_PROVIDER_ID_CONFLICT",
                ) from error

            raise

    def add_message(self, event: MessageEvent) -> None:
        """Registra un mensaje entrante pendiente."""

        if event.status is not EventStatus.PENDING:
            raise ValidationError(
                "Un mensaje nuevo debe estar pendiente.",
                field="status",
            )

        if event.attempts != 0:
            raise ValidationError(
                "Un mensaje nuevo no debe tener intentos.",
                field="attempts",
            )

        if event.processed_at is not None or event.last_error is not None:
            raise ValidationError(
                "Un mensaje nuevo no puede estar procesado.",
            )

        model = self._message_mapper.to_model(event)

        self._session.add(model)
        self._flush()

    def get_message(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        *,
        for_update: bool = False,
    ) -> MessageEvent | None:
        model = self._get_model(
            MessageEventModel,
            restaurant_id,
            event_id,
            for_update=for_update,
        )

        if model is None:
            return None

        return self._message_mapper.to_domain(model)

    def get_message_by_provider_id(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
    ) -> MessageEvent | None:
        EventMappingValidator.validate_key(
            provider_message_id,
            255,
        )

        statement = self._base_statement(
            MessageEventModel,
            restaurant_id,
        ).where(
            MessageEventModel.provider_message_id == provider_message_id,
        )

        statement = self._apply_lock(
            statement,
            False,
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._message_mapper.to_domain(model)

    def update_message(self, event: MessageEvent) -> None:
        """Actualiza el procesamiento sin alterar el mensaje original."""

        model = self._get_model(
            MessageEventModel,
            event.restaurant_id,
            event.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError(
                "MessageEvent",
                event.id,
            )

        current = self._message_mapper.to_domain(model)

        if (
            current.status
            in {
                EventStatus.COMPLETED,
                EventStatus.DEAD_LETTER,
            }
            and event != current
        ):
            raise ConflictError(
                "No se puede modificar un mensaje finalizado.",
                code="MESSAGE_ALREADY_FINALIZED",
            )

        if event.attempts < current.attempts:
            raise ConflictError(
                "No se pueden reducir los intentos del mensaje.",
                code="MESSAGE_ATTEMPTS_CONFLICT",
            )

        if event.status is EventStatus.COMPLETED and event.processed_at is None:
            raise ValidationError(
                "El mensaje completado requiere fecha de procesamiento.",
                field="processed_at",
            )

        self._message_mapper.update_model(
            event,
            model,
        )

        self._flush()

    # Eventos de automatizacion: fase 11.8.5.

    @staticmethod
    def _validate_batch_limit(limit: int) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "Limite de procesamiento invalido.",
                field="limit",
            )

    @staticmethod
    def _validate_processing_date(now: datetime) -> None:
        if not isinstance(now, datetime) or now.utcoffset() is None:
            raise ValidationError(
                "La fecha requiere zona horaria.",
                field="now",
            )

    def add_automation(self, event: AutomationEvent) -> None:
        if event.status is not EventStatus.PENDING:
            raise ValidationError(
                "Un evento nuevo debe estar pendiente.",
                field="status",
            )

        if event.attempts != 0:
            raise ValidationError(
                "Un evento nuevo no debe tener intentos.",
                field="attempts",
            )

        if any(
            value is not None
            for value in (
                event.locked_at,
                event.locked_by,
                event.lock_token,
                event.processed_at,
                event.last_error,
            )
        ):
            raise ValidationError(
                "Un evento nuevo no puede estar procesado o bloqueado."
            )

        model = self._automation_mapper.to_model(event)

        self._session.add(model)
        self._flush()

    def get_automation(
        self,
        restaurant_id: UUID,
        event_id: UUID,
        *,
        for_update: bool = False,
    ) -> AutomationEvent | None:
        model = self._get_model(
            AutomationEventModel,
            restaurant_id,
            event_id,
            for_update=for_update,
        )

        if model is None:
            return None

        return self._automation_mapper.to_domain(model)

    def get_automation_by_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> AutomationEvent | None:
        EventMappingValidator.validate_key(
            idempotency_key,
            150,
        )

        statement = self._base_statement(
            AutomationEventModel,
            restaurant_id,
        ).where(
            AutomationEventModel.idempotency_key == idempotency_key,
        )

        statement = self._apply_lock(statement, False)

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._automation_mapper.to_domain(model)

    def claim_automation_events(
        self,
        restaurant_id: UUID,
        *,
        worker_id: str,
        now: datetime,
        limit: int = 20,
    ) -> list[AutomationEvent]:
        self._validate_batch_limit(limit)
        self._validate_processing_date(now)

        EventMappingValidator.validate_key(worker_id, 100)

        statement = (
            self._base_statement(
                AutomationEventModel,
                restaurant_id,
            )
            .where(
                AutomationEventModel.status.in_(
                    (EventStatus.PENDING, EventStatus.FAILED),
                ),
                AutomationEventModel.available_at <= now,
                AutomationEventModel.attempts < AutomationEventModel.max_attempts,
                AutomationEventModel.lock_token.is_(None),
                AutomationEventModel.locked_at.is_(None),
                AutomationEventModel.locked_by.is_(None),
            )
            .order_by(
                AutomationEventModel.available_at.asc(),
                AutomationEventModel.id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )

        models = self._session.scalars(statement).all()

        if not models:
            return []

        for model in models:
            model.status = EventStatus.PROCESSING
            model.attempts += 1
            model.locked_at = now
            model.locked_by = worker_id
            model.lock_token = uuid4()

        self._flush()

        return [self._automation_mapper.to_domain(model) for model in models]

    def update_automation(
        self,
        event: AutomationEvent,
        *,
        expected_lock_token: UUID,
    ) -> bool:
        if not isinstance(expected_lock_token, UUID):
            raise ValidationError(
                "Token de bloqueo invalido.",
                field="expected_lock_token",
            )

        model = self._get_model(
            AutomationEventModel,
            event.restaurant_id,
            event.id,
            for_update=True,
        )

        if (
            model is None
            or model.status is not EventStatus.PROCESSING
            or model.lock_token != expected_lock_token
        ):
            return False

        if event.attempts != model.attempts or event.max_attempts != model.max_attempts:
            raise ConflictError(
                "No se pueden modificar los intentos reservados.",
                code="AUTOMATION_ATTEMPTS_CONFLICT",
            )

        if event.status not in {
            EventStatus.COMPLETED,
            EventStatus.FAILED,
            EventStatus.DEAD_LETTER,
        }:
            raise ValidationError(
                "Estado de finalizacion invalido.",
                field="status",
            )

        if event.status is EventStatus.FAILED:
            if event.attempts >= event.max_attempts:
                raise ValidationError("El evento agoto sus intentos.")

            if event.processed_at is not None:
                raise ValidationError(
                    "Un evento pendiente de reintento no esta finalizado."
                )

        elif event.processed_at is None:
            raise ValidationError(
                "El evento finalizado requiere fecha de procesamiento.",
                field="processed_at",
            )

        if (
            event.lock_token is not None
            or event.locked_at is not None
            or event.locked_by is not None
        ):
            raise ValidationError("El evento debe liberar su bloqueo.")

        self._automation_mapper.update_model(event, model)
        self._flush()

        return True

    def _validate_recovery_parameters(
        self,
        locked_before: datetime,
        now: datetime,
        limit: int,
    ) -> None:
        self._validate_batch_limit(limit)
        self._validate_processing_date(now)
        self._validate_processing_date(locked_before)

        if locked_before >= now:
            raise ValidationError(
                "La fecha de corte debe ser anterior a la fecha actual.",
                field="locked_before",
            )

    def recover_stale_automations(
        self,
        restaurant_id: UUID,
        *,
        locked_before: datetime,
        now: datetime,
        limit: int = 100,
    ) -> int:
        self._validate_recovery_parameters(
            locked_before,
            now,
            limit,
        )

        statement = (
            self._base_statement(
                AutomationEventModel,
                restaurant_id,
            )
            .where(
                AutomationEventModel.status == EventStatus.PROCESSING,
                AutomationEventModel.locked_at <= locked_before,
            )
            .order_by(
                AutomationEventModel.locked_at.asc(),
                AutomationEventModel.id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )

        models = self._session.scalars(statement).all()

        if not models:
            return 0

        for model in models:
            model.locked_at = None
            model.locked_by = None
            model.lock_token = None
            model.last_error = "AUTOMATION_LOCK_EXPIRED"

            if model.attempts >= model.max_attempts:
                model.status = EventStatus.DEAD_LETTER
                model.processed_at = now
            else:
                model.status = EventStatus.FAILED
                model.available_at = now
                model.processed_at = None

        self._flush()

        return len(models)

    def add_notification(
        self,
        notification: NotificationDelivery,
    ) -> None:
        if notification.status is not NotificationStatus.PENDING:
            raise ValidationError(
                "Una notificacion nueva debe estar pendiente.",
                field="status",
            )

        if notification.attempts != 0:
            raise ValidationError(
                "Una notificacion nueva no debe tener intentos.",
                field="attempts",
            )

        if any(
            value is not None
            for value in (
                notification.provider_message_id,
                notification.locked_at,
                notification.lock_token,
                notification.sent_at,
                notification.delivered_at,
                notification.read_at,
                notification.last_error,
            )
        ):
            raise ValidationError("Una notificacion nueva no puede estar procesada.")

        model = self._notification_mapper.to_model(notification)

        self._session.add(model)
        self._flush()

    def get_notification(
        self,
        restaurant_id: UUID,
        notification_id: UUID,
        *,
        for_update: bool = False,
    ) -> NotificationDelivery | None:
        model = self._get_model(
            NotificationDeliveryModel,
            restaurant_id,
            notification_id,
            for_update=for_update,
        )

        if model is None:
            return None

        return self._notification_mapper.to_domain(model)

    def get_notification_by_key(
        self,
        restaurant_id: UUID,
        idempotency_key: str,
    ) -> NotificationDelivery | None:
        EventMappingValidator.validate_key(
            idempotency_key,
            150,
        )

        statement = self._base_statement(
            NotificationDeliveryModel,
            restaurant_id,
        ).where(
            NotificationDeliveryModel.idempotency_key == idempotency_key,
        )

        statement = self._apply_lock(statement, False)

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._notification_mapper.to_domain(model)

    def get_notification_by_provider_id(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
    ) -> NotificationDelivery | None:
        EventMappingValidator.validate_key(
            provider_message_id,
            255,
        )

        statement = self._base_statement(
            NotificationDeliveryModel,
            restaurant_id,
        ).where(
            NotificationDeliveryModel.provider_message_id == provider_message_id,
        )

        statement = self._apply_lock(statement, False)

        model = self._session.scalars(
            statement,
        ).one_or_none()

        if model is None:
            return None

        return self._notification_mapper.to_domain(model)

    def claim_notifications(
        self,
        restaurant_id: UUID,
        *,
        now: datetime,
        limit: int = 20,
    ) -> list[NotificationDelivery]:
        self._validate_batch_limit(limit)
        self._validate_processing_date(now)

        statement = (
            self._base_statement(
                NotificationDeliveryModel,
                restaurant_id,
            )
            .where(
                NotificationDeliveryModel.status.in_(
                    (
                        NotificationStatus.PENDING,
                        NotificationStatus.FAILED,
                    ),
                ),
                or_(
                    NotificationDeliveryModel.next_retry_at.is_(None),
                    NotificationDeliveryModel.next_retry_at <= now,
                ),
                NotificationDeliveryModel.attempts
                < NotificationDeliveryModel.max_attempts,
                NotificationDeliveryModel.lock_token.is_(None),
                NotificationDeliveryModel.locked_at.is_(None),
                NotificationDeliveryModel.provider_message_id.is_(None),
                NotificationDeliveryModel.sent_at.is_(None),
            )
            .order_by(
                NotificationDeliveryModel.next_retry_at.asc().nulls_first(),
                NotificationDeliveryModel.created_at.asc(),
                NotificationDeliveryModel.id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )

        models = self._session.scalars(statement).all()

        if not models:
            return []

        for model in models:
            model.status = NotificationStatus.PROCESSING
            model.attempts += 1
            model.locked_at = now
            model.lock_token = uuid4()
            model.next_retry_at = None

        self._flush()

        return [self._notification_mapper.to_domain(model) for model in models]

    def update_notification(
        self,
        notification: NotificationDelivery,
        *,
        expected_lock_token: UUID,
    ) -> bool:
        if not isinstance(expected_lock_token, UUID):
            raise ValidationError(
                "Token de bloqueo invalido.",
                field="expected_lock_token",
            )

        model = self._get_model(
            NotificationDeliveryModel,
            notification.restaurant_id,
            notification.id,
            for_update=True,
        )

        if (
            model is None
            or model.status is not NotificationStatus.PROCESSING
            or model.lock_token != expected_lock_token
        ):
            return False

        if (
            notification.attempts != model.attempts
            or notification.max_attempts != model.max_attempts
        ):
            raise ConflictError(
                "No se pueden modificar los intentos reservados.",
                code="NOTIFICATION_ATTEMPTS_CONFLICT",
            )

        if not isinstance(notification.status, NotificationStatus):
            raise ValidationError("Estado de notificacion invalido.")

        if notification.status not in {
            NotificationStatus.SENT,
            NotificationStatus.FAILED,
            NotificationStatus.DEAD_LETTER,
        }:
            raise ValidationError(
                "Estado de finalizacion invalido.",
                field="status",
            )

        if notification.lock_token is not None or notification.locked_at is not None:
            raise ValidationError("La notificacion debe liberar su bloqueo.")

        if notification.delivered_at is not None or notification.read_at is not None:
            raise ValidationError(
                "La entrega y lectura requieren confirmacion del proveedor."
            )

        if notification.status is NotificationStatus.SENT:
            EventMappingValidator.validate_key(
                notification.provider_message_id,
                255,
            )

            if notification.sent_at is None:
                raise ValidationError(
                    "La notificacion enviada requiere fecha de envio."
                )

            if notification.next_retry_at is not None:
                raise ValidationError(
                    "Una notificacion enviada no requiere reintentos."
                )

        else:
            if (
                notification.provider_message_id is not None
                or notification.sent_at is not None
            ):
                raise ValidationError(
                    "Una notificacion fallida no puede confirmar envio."
                )

            if notification.status is NotificationStatus.FAILED:
                if notification.attempts >= notification.max_attempts:
                    raise ValidationError("La notificacion agoto sus intentos.")

                self._validate_processing_date(
                    notification.next_retry_at,
                )

                if notification.next_retry_at <= model.locked_at:
                    raise ValidationError(
                        "El reintento debe ser posterior a la reserva."
                    )

            elif notification.next_retry_at is not None:
                raise ValidationError(
                    "Una notificacion finalizada no requiere reintentos."
                )

        self._notification_mapper.update_model(
            notification,
            model,
        )

        self._flush()

        return True

    def recover_stale_notifications(
        self,
        restaurant_id: UUID,
        *,
        locked_before: datetime,
        now: datetime,
        limit: int = 100,
    ) -> int:
        self._validate_recovery_parameters(
            locked_before,
            now,
            limit,
        )

        statement = (
            self._base_statement(
                NotificationDeliveryModel,
                restaurant_id,
            )
            .where(
                NotificationDeliveryModel.status == NotificationStatus.PROCESSING,
                NotificationDeliveryModel.locked_at <= locked_before,
            )
            .order_by(
                NotificationDeliveryModel.locked_at.asc(),
                NotificationDeliveryModel.id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )

        models = self._session.scalars(statement).all()

        if not models:
            return 0

        for model in models:
            model.locked_at = None
            model.lock_token = None
            model.next_retry_at = None

            if model.provider_message_id is not None and model.sent_at is not None:
                model.status = NotificationStatus.SENT
                model.last_error = None
            else:
                model.status = NotificationStatus.DEAD_LETTER
                model.last_error = "NOTIFICATION_DELIVERY_UNCERTAIN"

        self._flush()

        return len(models)

    def apply_delivery_receipt(
        self,
        restaurant_id: UUID,
        provider_message_id: str,
        status: str,
        timestamp: datetime,
    ) -> bool:

        EventMappingValidator.validate_key(
            provider_message_id,
            255,
        )

        self._validate_processing_date(timestamp)

        statement = self._base_statement(
            NotificationDeliveryModel,
            restaurant_id,
        ).where(
            NotificationDeliveryModel.provider_message_id == provider_message_id,
        )

        statement = self._apply_lock(statement, True)

        model = self._session.scalars(statement).one_or_none()

        if model is None:
            return False

        notification = self._notification_mapper.to_domain(model)

        receipt = WhatsAppReceipt(
            provider_message_id=provider_message_id,
            status=status,
            timestamp=timestamp,
        )

        if not DeliveryStatusPolicy.apply(notification, receipt):
            return False

        self._notification_mapper.update_model(
            notification,
            model,
        )

        self._flush()

        return True
