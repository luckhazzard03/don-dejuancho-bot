from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from app.core.permissions import PermissionPolicy
from app.domain.entities.conversation import ConversationSession
from app.domain.enums.conversation_state import ConversationState
from app.domain.enums.permission import Permission
from app.domain.exceptions import (
    AuthorizationError,
    NotFoundError,
)
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.domain.value_objects import PhoneNumber


class ConversationService:
    """Administracion transaccional de conversaciones."""

    TIMEOUT_MINUTES = 60

    def __init__(self, uow: UnitOfWork) -> None:
        self._uow = uow
        self._permissions = PermissionPolicy()

    def _ensure_restaurant(self, restaurant_id: UUID) -> None:
        restaurant = self._uow.restaurants.get_by_id(restaurant_id)

        if restaurant is None:
            raise NotFoundError("Restaurante", restaurant_id)

        restaurant.ensure_active()

    def _authorize(
        self,
        restaurant_id: UUID,
        user_id: UUID,
        permission: Permission,
    ) -> None:
        user = self._uow.users.get_by_id(restaurant_id, user_id)

        if user is None:
            raise AuthorizationError("Empleado no autorizado.")

        user.ensure_active()

        self._permissions.require_permission(user.role, permission)

    def get_in_transaction(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        *,
        for_update: bool = False,
    ) -> ConversationSession:
        repository = self._uow.conversations

        conversation = (
            repository.get_for_update(restaurant_id, conversation_id)
            if for_update
            else repository.get_by_id(restaurant_id, conversation_id)
        )

        if conversation is None:
            raise NotFoundError("Conversacion", conversation_id)

        return conversation

    def get_or_create_in_transaction(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> ConversationSession:
        self._ensure_restaurant(restaurant_id)

        conversation = self._uow.conversations.get_open_by_phone(
            restaurant_id,
            phone,
            for_update=True,
        )

        if conversation is not None:
            if not conversation.is_expired:
                return conversation

            conversation.expire()
            self._uow.conversations.update(conversation)

        conversation = ConversationSession.create(
            restaurant_id,
            phone,
            timeout_minutes=self.TIMEOUT_MINUTES,
        )

        customer = self._uow.customers.get_by_phone(restaurant_id, phone)

        if customer is not None:
            conversation.attach_customer(customer)

        self._uow.conversations.add(conversation)

        return conversation

    def get_or_create(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_or_create_in_transaction(restaurant_id, phone)

            self._uow.commit()

            return conversation

    def register_customer_message(
        self,
        restaurant_id: UUID,
        phone: PhoneNumber,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_or_create_in_transaction(restaurant_id, phone)

            conversation.register_customer_message(self.TIMEOUT_MINUTES)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def change_state(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        state: ConversationState,
        context: dict[str, Any] | None = None,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            conversation.change_state(state)

            if context is not None:
                conversation.update_context(**context)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def attach_customer(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        customer_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            customer = self._uow.customers.get_by_id(restaurant_id, customer_id)

            if customer is None:
                raise NotFoundError("Cliente", customer_id)

            conversation.attach_customer(customer)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def attach_cart(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        cart_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            cart = self._uow.carts.get_for_update(restaurant_id, cart_id)

            if cart is None:
                raise NotFoundError("Carrito", cart_id)

            conversation.attach_cart(cart)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def request_human_support(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        phone: PhoneNumber,
    ) -> ConversationSession:
        with self._uow:
            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            if conversation.phone != phone:
                raise AuthorizationError("Conversacion no autorizada.")

            if conversation.requires_human:
                return conversation

            conversation.request_human_support()

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def assign_staff(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        actor_id: UUID,
        assigned_user_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            self._authorize(
                restaurant_id,
                actor_id,
                Permission.CONVERSATION_ASSIGN,
            )

            self._authorize(
                restaurant_id,
                assigned_user_id,
                Permission.CONVERSATION_RESUME,
            )

            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            conversation.assign_staff(assigned_user_id)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def resume_automation(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.CONVERSATION_RESUME,
            )

            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            conversation.resume_automation(self.TIMEOUT_MINUTES)

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def reset(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.CONVERSATION_RESET,
            )

            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            conversation.reset()

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation

    def expire_sessions(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 100,
    ) -> int:
        with self._uow:
            candidates = self._uow.conversations.list_expired(
                restaurant_id,
                before=datetime.now(UTC),
                limit=limit,
            )

            count = 0

            for candidate in candidates:
                conversation = self._uow.conversations.get_for_update(
                    restaurant_id, candidate.id
                )

                if (
                    conversation is None
                    or conversation.is_terminal
                    or not conversation.is_expired
                ):
                    continue

                conversation.expire()
                self._uow.conversations.update(conversation)
                count += 1

            self._uow.commit()

            return count

    def get_conversation(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            return self.get_in_transaction(restaurant_id, conversation_id)

    def list_conversations(
        self,
        restaurant_id: UUID,
        *,
        limit: int = 50,
        offset: int = 0,
    ) -> list[ConversationSession]:
        with self._uow:
            return self._uow.conversations.list_by_restaurant(
                restaurant_id,
                limit=limit,
                offset=offset,
            )

    def staff_handoff(
        self,
        restaurant_id: UUID,
        conversation_id: UUID,
        user_id: UUID,
    ) -> ConversationSession:
        with self._uow:
            self._authorize(
                restaurant_id,
                user_id,
                Permission.CONVERSATION_HANDOFF,
            )

            conversation = self.get_in_transaction(
                restaurant_id,
                conversation_id,
                for_update=True,
            )

            if conversation.requires_human:
                return conversation

            conversation.request_human_support()

            self._uow.conversations.update(conversation)
            self._uow.commit()

            return conversation
