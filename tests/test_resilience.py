"""A slow domain peer must not freeze the OS control plane."""

import threading
import hashlib
from notations_os.control import encode

import pytest

from notations_os.control import Controller


class HeldPeer:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = []

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        self.entered.set()
        if not self.release.wait(5):
            raise TimeoutError("Test cleanup did not release the peer")
        return {
            "schema": "nfp.peer-result.v1",
            "request_sha256": hashlib.sha256(encode(arguments).encode()).hexdigest(),
            "target": "nfp",
            "request_id": arguments["request_id"],
            "status": "completed",
            "result": {"mode": "research"},
        }


class AvailablePeer:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        return {"authority": {"authorizes_actuation": False}}


class Worker:
    def __init__(self, action):
        self.started = threading.Event()
        self.done = threading.Event()
        self.result = None
        self.error = None

        def run():
            self.started.set()
            try:
                self.result = action()
            except BaseException as exc:
                self.error = exc
            finally:
                self.done.set()

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()


@pytest.fixture
def held_request(tmp_path):
    finance, engineering = HeldPeer(), AvailablePeer()
    controller = Controller(
        {"nfp": finance, "ncp": engineering}, tmp_path / "os.sqlite"
    )
    workers = []

    def start(action):
        worker = Worker(action)
        workers.append(worker)
        assert worker.started.wait(1), "Test worker was not scheduled"
        return worker

    def submit():
        return controller.submit(
            "nfp", "backtest", {"dataset": "market", "lookback": 2}, "held"
        )

    first = None
    try:
        first = start(submit)
        assert finance.entered.wait(1), "Initial request did not reach the peer"
        yield controller, finance, engineering, start, submit
    finally:
        # Always unblock and join every worker, including when an assertion fails.
        finance.release.set()
        for worker in workers:
            worker.thread.join(3)
        alive = [worker for worker in workers if worker.thread.is_alive()]
        if not alive:
            controller.close()
        assert not alive, "Worker leaked after releasing the test peer"
        assert all(worker.error is None for worker in workers), [
            repr(worker.error) for worker in workers if worker.error is not None
        ]
        if first is not None:
            assert first.result["state"] == "completed"


@pytest.mark.parametrize("control", ["pause", "overview", "other_peer"])
def test_held_peer_does_not_block_independent_controls(held_request, control):
    controller, finance, engineering, start, _ = held_request
    actions = {
        "pause": lambda: controller.set_paused(True),
        "overview": controller.overview,
        "other_peer": lambda: controller.submit(
            "ncp", "analyze", {"source": "source", "graph": "baseline"}, "other"
        ),
    }
    worker = start(actions[control])

    assert worker.done.wait(0.5), f"{control} blocked behind the held financial peer"
    assert worker.error is None
    assert not finance.release.is_set()
    if control == "pause":
        assert worker.result == {"paused": True}
    elif control == "overview":
        assert worker.result["runs"][0]["request_id"] == "held"
        assert worker.result["runs"][0]["state"] == "outcome_unknown"
    else:
        assert worker.result["state"] == "completed"
        assert len(engineering.calls) == 1


def test_duplicate_in_flight_returns_receipt_without_second_dispatch(held_request):
    _, finance, _, start, submit = held_request
    duplicate = start(submit)

    assert duplicate.done.wait(0.5), (
        "Duplicate blocked instead of returning its receipt"
    )
    assert duplicate.error is None
    assert duplicate.result["request_id"] == "held"
    assert duplicate.result["state"] == "outcome_unknown"
    assert len(finance.calls) == 1

    finance.release.set()
    # The original request can complete after the duplicate observes uncertainty.
    # Fixture cleanup joins the original worker and verifies its final outcome.
