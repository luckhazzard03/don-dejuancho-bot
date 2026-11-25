from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError

from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_status import ConversationStatus
from app.domain.exceptions import ConflictError, NotFoundError, ValidationError
from app.domain.interfaces.conversation_repository import ConversationRepository
from app.domain.value_objects.phone_number import PhoneNumber
from app.mappers.conversation_mapper import ConversationMapper
from app.models.conversation import (
    ConversationSession as ConversationSessionModel,
)


class SQLAlchemyConversationRepository(ConversationRepository):
    """Repositorio de persistencia de conversaciones."""

    def __init__(
        self,
        session: Session,
        mapper: ConversationMapper | None = None,
    ) -> None:
        self._session = session
        self._mapper = mapper or ConversationMapper()

    @staticmethod
    def _validate_pagination(
        limit: int,
        offset: int = 0,
    ) -> None:
        if (
            isinstance(limit, bool)
            or not isinstance(limit, int)
            or not 1 <= limit <= 500
        ):
            raise ValidationError(
                "Limite de consulta invalido.",
                field="limit",
            )

        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValidationError(
                "Desplazamiento de consulta invalido.",
                field="offset",
            )

    @staticmethod
    def _base_statement(restaurant_id: UUID):
        return select(ConversationSessionModel).where(
            ConversationSessionModel.restaurant_id == restaurant_id,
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
    ) -> ConversationSessionModel | None:
        statement = self._base_statement(
            restaurant_id,
        ).where(
            ConversationSessionModel.id == entity_id,
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        return self._session.scalars(
            statement,
        ).one_or_none()

    def _hydrate_one(
        self,
        model: ConversationSessionModel | None,
    ) -> ConversationSession | None:
        if model is None:
            return None

        return self._mapper.to_domain(model)

    def _hydrate_many(
        self,
        statement,
    ) -> list[ConversationSession]:
        statement = statement.execution_options(
            populate_existing=True,
        )

        models = self._session.scalars(
            statement,
        ).all()

        return [self._mapper.to_domain(model) for model in models]

    def get_by_id(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> ConversationSession | None:
        return self._hydrate_one(
            self._get_model(
                restaurant_id,
                entity_id,
            ),
        )

    def get_for_update(
        self,
        restaurant_id: UUID,
        entity_id: UUID,
    ) -> ConversationSession | None:
        return self._hydrate_one(
            self._get_model(
                restaurant_id,
                entity_id,
                for_update=True,
            ),
        )

    def get_open_by_phone(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
        *,
        for_update: bool = False,
    ) -> ConversationSession | None:
        if not isinstance(phone, PhoneNumber):
            raise ValidationError(
                "Telefono de conversacion invalido.",
                field="phone",
            )

        statement = self._base_statement(
            restaurant_id,
        ).where(
            ConversationSessionModel.phone == phone.value,
            ConversationSessionModel.status.in_(
                (
                    ConversationStatus.ACTIVE,
                    ConversationStatus.HUMAN_HANDOFF,
                ),
            ),
        )

        statement = self._apply_lock(
            statement,
            for_update,
        )

        model = self._session.scalars(
            statement,
        ).one_or_none()

        return self._hydrate_one(model)

    def list_by_restaurant(
        self,
        restaurant_id: UUID,
        *,
        status: ConversationStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationSession]:
        self._validate_pagination(limit, offset)

        statement = self._base_statement(
            restaurant_id,
        )

        if status is not None:
            if not isinstance(status, ConversationStatus):
                raise ValidationError(
                    "Estado de conversacion invalido.",
                    field="status",
                )

            statement = statement.where(
                ConversationSessionModel.status == status,
            )

        statement = (
            statement.order_by(
                ConversationSessionModel.last_message_at.desc().nulls_last(),
                ConversationSessionModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        return self._hydrate_many(statement)

    def list_expired(
        self,
        restaurant_id: UUID,
        *,
        before: datetime,
        limit: int = 100,
    ) -> list[ConversationSession]:
        self._validate_pagination(limit)

        if not isinstance(before, datetime) or before.utcoffset() is None:
            raise ValidationError(
                "La fecha debe incluir zona horaria.",
                field="before",
            )

        statement = (
            self._base_statement(restaurant_id)
            .where(
                ConversationSessionModel.status == ConversationStatus.ACTIVE,
                ConversationSessionModel.expires_at.is_not(None),
                ConversationSessionModel.expires_at <= before,
            )
            .order_by(
                ConversationSessionModel.expires_at.asc(),
                ConversationSessionModel.id.asc(),
            )
            .limit(limit)
        )

        return self._hydrate_many(statement)

    def list_by_assigned_user(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationSession]:
        self._validate_pagination(limit, offset)

        statement = (
            self._base_statement(restaurant_id)
            .where(
                ConversationSessionModel.assigned_user_id == user_id,
                ConversationSessionModel.status == ConversationStatus.HUMAN_HANDOFF,
            )
            .order_by(
                ConversationSessionModel.last_message_at.desc().nulls_last(),
                ConversationSessionModel.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        )

        return self._hydrate_many(statement)

    def _flush(self) -> None:
        """Persiste cambios y traduce conflictos conocidos."""

        try:
            self._session.flush()
        except StaleDataError as error:
            raise ConflictError(
                "La conversacion fue modificada por otro proceso.",
                code="CONVERSATION_VERSION_CONFLICT",
            ) from error
        except IntegrityError as error:
            diagnostic = getattr(error.orig, "diag", None)

            constraint = getattr(
                diagnostic,
                "constraint_name",
                None,
            )

            if constraint == "uq_open_conversation_per_phone":
                raise ConflictError(
                    "Ya existe una conversacion abierta para este telefono.",
                    code="OPEN_CONVERSATION_CONFLICT",
                ) from error

            raise

    def add(self, entity: ConversationSession) -> None:
        """Registra una nueva conversacion activa."""

        if entity.status is not ConversationStatus.ACTIVE:
            raise ValidationError(
                "Una conversacion nueva debe estar activa.",
                field="status",
            )

        if entity.version != 1:
            raise ValidationError(
                "Una conversacion nueva debe iniciar en version 1.",
                field="version",
            )

        model = self._mapper.to_model(entity)

        self._session.add(model)
        self._flush()

    def update(self, entity: ConversationSession) -> None:
        """Persiste el estado y contexto de una conversacion."""

        model = self._get_model(
            entity.restaurant_id,
            entity.id,
            for_update=True,
        )

        if model is None:
            raise NotFoundError(
                "ConversationSession",
                entity.id,
            )

        self._mapper.update_model(
            entity,
            model,
        )

        self._flush()

        entity.version = model.version
