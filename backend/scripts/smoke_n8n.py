"""Prueba integral de FastAPI, PostgreSQL, Event Worker y n8n."""

import time
from datetime import UTC, datetime
from hashlib import sha256
from uuid import uuid4

from app.core.config import get_settings
from app.db.session import DatabaseManager
from app.db.unit_of_work import SQLAlchemyUnitOfWork
from app.domain.enums.event_status import EventStatus
from app.domain.enums.message_type import MessageType
from app.domain.value_objects import PhoneNumber
from app.services.event_service import EventService


class N8NSmokeTest:
    """Valida el procesamiento real de un mensaje simulado."""

    def __init__(self):
        self.settings = get_settings()
        self.manager = DatabaseManager(self.settings)
        self.uow = SQLAlchemyUnitOfWork(self.manager.create_session)
        self.service = EventService(self.uow)

    def run(self):
        if not self.settings.n8n_enabled:
            raise RuntimeError("n8n no esta habilitado.")

        if self.settings.whatsapp_enabled:
            raise RuntimeError("WhatsApp debe permanecer deshabilitado.")

        with self.uow:
            restaurant = self.uow.restaurants.get_by_slug(self.settings.business_slug)

            if restaurant is None:
                raise RuntimeError("Restaurante no encontrado.")

            restaurant_id = restaurant.id

        provider_id = f"smoke-n8n-{uuid4().hex}"

        data = {
            "restaurant_id": restaurant_id,
            "provider_message_id": provider_id,
            "sender_phone": PhoneNumber("+573000000000"),
            "message_type": MessageType.TEXT,
            "payload": {
                "text": "Hola",
                "action_id": None,
            },
            "provider_timestamp": datetime.now(UTC),
        }

        print("========== REGISTRO DEL MENSAJE ==========")

        message = self.service.register_message(**data)

        print("Message ID:", message.id)
        print("Provider ID:", provider_id)

        duplicate = self.service.register_message(**data)

        if duplicate.id != message.id:
            raise RuntimeError("Fallo de idempotencia.")

        print("Idempotencia de registro: OK")

        digest = sha256(provider_id.encode()).hexdigest()
        event_key = f"message:{digest}"

        print("========== PROCESAMIENTO ==========")

        deadline = time.monotonic() + 90
        previous = None

        while time.monotonic() < deadline:
            with self.uow:
                event = self.uow.events.get_automation_by_key(
                    restaurant_id,
                    event_key,
                )

            if event is None:
                raise RuntimeError("Evento no encontrado.")

            current = (event.status, event.attempts)

            if current != previous:
                print(
                    "Estado:",
                    event.status.value,
                    "| Intentos:",
                    event.attempts,
                    "| Error:",
                    event.last_error,
                    flush=True,
                )
                previous = current

            if event.status == EventStatus.COMPLETED:
                break

            if event.status == EventStatus.DEAD_LETTER:
                raise RuntimeError("Evento enviado a DEAD_LETTER.")

            time.sleep(2)

        else:
            raise RuntimeError("Tiempo de espera agotado.")

        processed = self.service.get_message(
            restaurant_id,
            message.id,
        )

        if processed.status != EventStatus.COMPLETED:
            raise RuntimeError("Mensaje no completado.")

        with self.uow:
            response = self.uow.events.get_automation_by_key(
                restaurant_id,
                f"chatbot:response:{message.id}",
            )

        if response is None:
            raise RuntimeError("Respuesta conversacional no encontrada.")

        print("========== RESULTADO ==========")
        print("Evento de automatizacion: OK")
        print("Mensaje procesado: OK")
        print("Respuesta conversacional: OK")
        print("Response ID:", response.id)
        print("PRUEBA DE PROCESAMIENTO EXITOSA")

    def close(self):
        self.manager.dispose()


def main():
    test = N8NSmokeTest()

    try:
        test.run()
    finally:
        test.close()


if __name__ == "__main__":
    main()
