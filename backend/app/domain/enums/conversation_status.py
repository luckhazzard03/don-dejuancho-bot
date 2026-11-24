from enum import StrEnum


class ConversationStatus(StrEnum):
    ACTIVE = "active"
    HUMAN_HANDOFF = "human_handoff"
    CLOSED = "closed"
    EXPIRED = "expired"
