from datetime import datetime
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableDict
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.mixins import TimestampMixin, UUIDMixin
from app.db.types import enum_type
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.conversation_status import ConversationStatus


class ConversationSession(UUIDMixin, TimestampMixin, Base):
    """Estado persistente de una conversación de WhatsApp."""

    __tablename__ = "conversation_sessions"

    __table_args__ = (
        ForeignKeyConstraint(
            ["restaurant_id", "customer_id"],
            ["customers.restaurant_id", "customers.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "cart_id"],
            ["carts.restaurant_id", "carts.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["restaurant_id", "assigned_user_id"],
            ["users.restaurant_id", "users.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "restaurant_id",
            "id",
            name="uq_conversation_sessions_restaurant_id",
        ),
        Index(
            "uq_open_conversation_per_phone",
            "restaurant_id",
            "phone",
            unique=True,
            postgresql_where=text("status IN ('active', 'human_handoff')"),
        ),
        CheckConstraint(
            "version >= 1",
            name="version_positive",
        ),
    )

    restaurant_id: Mapped[UUID] = mapped_column(
        ForeignKey(
            "restaurants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
        index=True,
    )

    customer_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
        index=True,
    )

    cart_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    assigned_user_id: Mapped[UUID | None] = mapped_column(
        nullable=True,
    )

    phone: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
    )

    state: Mapped[ConversationState] = mapped_column(
        enum_type(
            ConversationState,
            "conversation_state",
        ),
        default=ConversationState.MAIN_MENU,
        server_default=ConversationState.MAIN_MENU.value,
        nullable=False,
    )

    status: Mapped[ConversationStatus] = mapped_column(
        enum_type(
            ConversationStatus,
            "conversation_status",
        ),
        default=ConversationStatus.ACTIVE,
        server_default=ConversationStatus.ACTIVE.value,
        nullable=False,
    )

    context: Mapped[dict[str, Any]] = mapped_column(
        MutableDict.as_mutable(JSONB),
        default=dict,
        server_default=text("'{}'::jsonb"),
        nullable=False,
    )

    version: Mapped[int] = mapped_column(
        Integer,
        default=1,
        server_default="1",
        nullable=False,
    )

    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    last_customer_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __mapper_args__: ClassVar[dict[str, Any]] = {
        "version_id_col": version,
    }

    def is_active(self) -> bool:
        return self.status == ConversationStatus.ACTIVE

    def requires_human(self) -> bool:
        return self.status == ConversationStatus.HUMAN_HANDOFF

    def update_context(self, **values: Any) -> None:
        self.context = {
            **(self.context or {}),
            **values,
        }

    def clear_context(self) -> None:
        self.context = {}

    def __repr__(self) -> str:
        return f"ConversationSession(id={self.id}, state={self.state})"
