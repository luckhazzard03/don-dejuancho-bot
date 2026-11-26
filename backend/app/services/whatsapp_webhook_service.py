from typing import Any
from uuid import UUID

from app.domain.exceptions import NotFoundError
from app.domain.interfaces.unit_of_work import UnitOfWork
from app.integrations.whatsapp_normalizer import WhatsAppNormalizer
from app.services.event_service import EventService


class WhatsAppWebhookService:
    """Recepcion y persistencia de mensajes de WhatsApp."""

    def __init__(
        self,
        uow: UnitOfWork,
        normalizer: WhatsAppNormalizer,
        business_slug: str,
    ) -> None:
        self._uow = uow
        self._normalizer = normalizer
        self._business_slug = business_slug
        self._events = EventService(uow)

    def resolve_restaurant(self) -> UUID:
        with self._uow:
            restaurant = self._uow.restaurants.get_by_slug(self._business_slug)

            if restaurant is None:
                raise NotFoundError(
                    "Restaurante",
                    self._business_slug,
                )

            restaurant.ensure_active()

            return restaurant.id

    def receive(self, payload: dict[str, Any]) -> int:
        messages = self._normalizer.normalize(payload)

        receipts = self._normalizer.normalize_receipts(payload)

        if not messages and not receipts:
            return 0

        restaurant_id = self.resolve_restaurant()

        for message in messages:
            self._events.register_message(
                restaurant_id=restaurant_id,
                provider_message_id=message.provider_message_id,
                sender_phone=message.sender,
                message_type=message.message_type,
                payload=message.payload,
                provider_timestamp=message.provider_timestamp,
            )

        if receipts:
            with self._uow:
                for receipt in receipts:
                    self._uow.events.apply_delivery_receipt(
                        restaurant_id,
                        receipt.provider_message_id,
                        receipt.status,
                        receipt.timestamp,
                    )

                self._uow.commit()

        return len(messages)
