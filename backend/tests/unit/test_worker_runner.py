from threading import Event
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from app.workers.runner import WorkerRunner


@pytest.fixture
def settings():
    config = MagicMock()
    config.worker_batch_size = 3
    config.worker_poll_seconds = 2
    config.worker_error_seconds = 10
    config.worker_recovery_seconds = 60
    return config


@pytest.fixture
def worker():
    result = MagicMock()
    result.recover_stale.return_value = 0
    result.run_once.return_value = 0
    return result


@pytest.fixture
def stop():
    return Event()


@pytest.fixture
def runner(worker, settings, stop):
    return WorkerRunner(
        worker,
        uuid4(),
        settings,
        stop,
    )


def test_process_batch(runner, worker):
    worker.run_once.side_effect = [1, 1, 1]

    assert runner._process_batch() == 3
    assert worker.run_once.call_count == 3


def test_empty_queue(runner, worker):
    assert runner._process_batch() == 0
    worker.run_once.assert_called_once()


def test_partial_batch(runner, worker):
    worker.run_once.side_effect = [1, 0]

    assert runner._process_batch() == 1
    assert worker.run_once.call_count == 2


def test_stopped_batch(runner, worker, stop):
    stop.set()

    assert runner._process_batch() == 0
    worker.run_once.assert_not_called()


def test_shutdown_after_current_record(
    runner,
    worker,
    stop,
):
    def process(*args, **kwargs):
        stop.set()
        return 1

    worker.run_once.side_effect = process

    assert runner._process_batch() == 1
    worker.run_once.assert_called_once()


def test_startup_recovery(runner, worker, stop):
    def process(*args, **kwargs):
        stop.set()
        return 1

    worker.run_once.side_effect = process

    runner.run()

    worker.recover_stale.assert_called_once()
    worker.run_once.assert_called_once()


def test_already_stopped(runner, worker, stop):
    stop.set()

    runner.run()

    worker.recover_stale.assert_not_called()
    worker.run_once.assert_not_called()


def test_database_failure(worker, settings):
    stop = MagicMock()
    stop.is_set.side_effect = [False, False, True]

    worker.run_once.side_effect = OperationalError(
        None,
        None,
        Exception("Connection lost"),
    )

    runner = WorkerRunner(
        worker,
        uuid4(),
        settings,
        stop,
    )

    runner.run()

    stop.wait.assert_called_once_with(10)


def test_idle_wait(worker, settings):
    stop = MagicMock()
    stop.is_set.side_effect = [False, False, True]

    runner = WorkerRunner(
        worker,
        uuid4(),
        settings,
        stop,
    )

    runner.run()

    stop.wait.assert_called_once_with(2)


def test_unexpected_error_propagates(
    runner,
    worker,
):
    worker.run_once.side_effect = RuntimeError("Unexpected failure")

    with pytest.raises(RuntimeError):
        runner.run()
