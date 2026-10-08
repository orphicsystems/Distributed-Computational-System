import hashlib
import pytest
from notations_os.control import Controller, encode


class Peer:
    def __init__(self):
        self.calls = []
        self.fail = False

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        if self.fail:
            raise TimeoutError("ambiguous")
        if tool == "nfp_run":
            return {
                "schema": "nfp.peer-result.v1",
                "request_sha256": hashlib.sha256(
                    encode(arguments).encode()
                ).hexdigest(),
                "target": "nfp",
                "request_id": arguments["request_id"],
                "status": "completed",
                "result": {"mode": "research", "value": 42},
            }
        return {"authority": {"authorizes_actuation": False}, "status": "completed"}


def test_peer_routing_persistent_retry_and_conflict(tmp_path):
    finance, engineering = Peer(), Peer()
    path = tmp_path / "os.sqlite"
    os = Controller({"nfp": finance, "ncp": engineering}, path)
    first = os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "one")
    assert first["state"] == "completed"
    assert first["system"] == "nfp"
    assert len(finance.calls) == 1 and not engineering.calls
    os.close()
    os = Controller({"nfp": finance, "ncp": engineering}, path)
    assert (
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "one")
        == first
    )
    assert len(finance.calls) == 1
    with pytest.raises(ValueError):
        os.submit("ncp", "analyze", {"source": "source", "graph": "baseline"}, "one")
    os.submit("ncp", "analyze", {"source": "source", "graph": "baseline"}, "two")
    assert engineering.calls[-1] == (
        "net_execute",
        {
            "source": "source",
            "graph": "baseline",
            "attempt": "os-" + hashlib.sha256(b"two").hexdigest(),
        },
    )
    os.close()


def test_pause_persists_but_allows_inspection_and_old_receipts(tmp_path):
    path = tmp_path / "os.sqlite"
    peer = Peer()
    os = Controller({"nfp": peer}, path)
    old = os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "old")
    os.set_paused(True)
    os.close()
    os = Controller({"nfp": peer}, path)
    assert os.overview()["paused"] is True
    with pytest.raises(ValueError):
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "new")
    assert os.get("old") == old
    assert os.submit("nfp", "capabilities", {}, "read")["state"] == "completed"
    os.set_paused(False)
    assert (
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "new")[
            "state"
        ]
        == "completed"
    )
    os.close()


def test_timeout_is_unknown_and_never_automatically_retried(tmp_path):
    peer = Peer()
    peer.fail = True
    os = Controller({"nfp": peer}, tmp_path / "os.sqlite")
    r = os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "one")
    assert r["state"] == "outcome_unknown"
    assert (
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "one") == r
    )
    assert len(peer.calls) == 1
    os.close()


@pytest.mark.parametrize(
    "system,operation,args",
    [
        ("ncp", "propose", {}),
        ("nfp", "analyze", {}),
        ("other", "capabilities", {}),
        ("nfp", "approve", {}),
        ("nfp", "backtest", {"dataset": "market", "lookback": 2, "command": "x"}),
        (
            "ncp",
            "analyze",
            {"source": "source", "graph": "baseline", "attempt": "injected"},
        ),
        ("nfp", "propose", {"dataset": "market", "quantity": "1", "mode": "live"}),
    ],
)
def test_untrusted_requests_cannot_expand_authority(tmp_path, system, operation, args):
    peer = Peer()
    os = Controller({"nfp": peer, "ncp": peer}, tmp_path / "os.sqlite")
    with pytest.raises(ValueError):
        os.submit(system, operation, args, "bad")
    assert not peer.calls
    os.close()


def test_wrong_peer_identity_never_reported_as_success(tmp_path):
    peer = Peer()
    peer.call = lambda *args: {
        "target": "ncp",
        "request_id": "one",
        "status": "completed",
        "result": {},
    }
    os = Controller({"nfp": peer}, tmp_path / "os.sqlite")
    assert (
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "one")[
            "state"
        ]
        == "outcome_unknown"
    )
    os.close()


def test_crash_receipt_survives_reopen_without_dispatch(tmp_path):
    peer = Peer()

    def crash(*args):
        raise KeyboardInterrupt()

    peer.call = crash
    path = tmp_path / "os.sqlite"
    os = Controller({"nfp": peer}, path)
    with pytest.raises(KeyboardInterrupt):
        os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "crash")
    os.close()
    restored = Peer()
    os = Controller({"nfp": restored}, path)
    result = os.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "crash")
    assert result["state"] == "outcome_unknown"
    assert not restored.calls
    os.close()


def test_parallel_duplicate_requests_dispatch_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    peer = Peer()
    os = Controller({"nfp": peer}, tmp_path / "os.sqlite")

    def call():
        return os.submit(
            "nfp", "backtest", {"dataset": "market", "lookback": 2}, "same"
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: call(), range(2)))
    assert all(r["state"] in {"completed", "outcome_unknown"} for r in results)
    assert os.get("same")["state"] == "completed"
    assert len(peer.calls) == 1
    os.close()


def test_refusal_retains_domain_evidence(tmp_path):
    from notations_os.control import ToolRefused

    peer = Peer()

    def refuse(*args):
        raise ToolRefused("refused", {"status": "refused", "reason": "not_bound"})

    peer.call = refuse
    os = Controller({"ncp": peer}, tmp_path / "os.sqlite")
    result = os.submit(
        "ncp", "analyze", {"source": "source", "graph": "baseline"}, "r1"
    )
    assert result["state"] == "refused"
    assert result["result"]["reason"] == "not_bound"
    os.close()


@pytest.mark.parametrize(
    "change", [{"schema": "wrong"}, {"request_sha256": "0" * 64}, {"result": None}]
)
def test_completed_peer_evidence_must_bind_request_and_include_result(tmp_path, change):
    peer = Peer()
    original = peer.call

    def call(tool, arguments):
        result = original(tool, arguments)
        result.update(change)
        return result

    peer.call = call
    c = Controller({"nfp": peer}, tmp_path / "os.db")
    try:
        assert (
            c.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "r")[
                "state"
            ]
            == "outcome_unknown"
        )
    finally:
        c.close()
