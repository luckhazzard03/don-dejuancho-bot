from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.workers.event_worker import EventWorker
from app.workers.outbox_worker import OutboxWorker


@pytest.fixture
def environment():
    uow = MagicMock()
    restaurant_id = uuid4()
    event = MagicMock()

    event.id = uuid4()
    event.restaurant_id = restaurant_id
    event.lock_token = uuid4()
    event.event_type = "message.received"

    return uow, restaurant_id, event


def test_event_worker_processes_event(environment):
    uow, restaurant_id, event = environment

    handler = MagicMock()

    worker = EventWorker(
        uow,
        "worker-01",
        {"message.received": handler},
    )

    worker._events = MagicMock()
    worker._events.claim.side_effect = [[event], []]

    assert worker.run_once(restaurant_id) == 1

    handler.assert_called_once_with(event)

    worker._events.complete.assert_called_once_with(
        restaurant_id,
        event.id,
        event.lock_token,
    )


def test_event_worker_retries_failure(environment):
    uow, restaurant_id, event = environment

    handler = MagicMock(side_effect=RuntimeError("Processing failed"))

    worker = EventWorker(
        uow,
        "worker-01",
        {"message.received": handler},
    )

    worker._events = MagicMock()
    worker._events.claim.side_effect = [[event], []]

    assert worker.run_once(restaurant_id) == 1

    worker._events.fail.assert_called_once_with(
        restaurant_id,
        event.id,
        event.lock_token,
        retryable=True,
    )

    worker._events.complete.assert_not_called()


def test_event_worker_rejects_unknown_event(environment):
    uow, restaurant_id, event = environment

    worker = EventWorker(uow, "worker-01", {})

    worker._events = MagicMock()
    worker._events.claim.side_effect = [[event], []]

    assert worker.run_once(restaurant_id) == 1

    worker._events.fail.assert_called_once_with(
        restaurant_id,
        event.id,
        event.lock_token,
        retryable=False,
    )


def test_outbox_worker_sends_notification(environment):
    uow, restaurant_id, notification = environment

    gateway = MagicMock()
    gateway.send.return_value = "wamid.sent"

    worker = OutboxWorker(uow, gateway)

    worker._notifications = MagicMock()
    worker._notifications.claim.side_effect = [
        [notification],
        [],
    ]

    assert worker.run_once(restaurant_id) == 1

    gateway.send.assert_called_once_with(notification)

    worker._notifications.mark_sent.assert_called_once_with(
        restaurant_id,
        notification.id,
        notification.lock_token,
        "wamid.sent",
    )


def test_outbox_worker_handles_uncertain_delivery(environment):
    uow, restaurant_id, notification = environment

    gateway = MagicMock()
    gateway.send.side_effect = TimeoutError()

    worker = OutboxWorker(uow, gateway)

    worker._notifications = MagicMock()
    worker._notifications.claim.side_effect = [
        [notification],
        [],
    ]

    assert worker.run_once(restaurant_id) == 1

    worker._notifications.mark_failed.assert_called_once_with(
        restaurant_id,
        notification.id,
        notification.lock_token,
        retryable=False,
        delivery_uncertain=True,
    )

    worker._notifications.mark_sent.assert_not_called()
