import hashlib
import pytest
from notations_os.control import Controller, encode
from test_control import Peer


def test_reconcile_only_reads_peer_and_checks_request_digest(tmp_path):
    p = Peer()
    c = Controller({"nfp": p}, tmp_path / "os.db")
    try:
        p.fail = True
        r = c.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "r")
        assert r["state"] == "outcome_unknown"
        bound = {
            "target": "nfp",
            "request_id": "r",
            "operation": "nfp_backtest",
            "arguments": {"dataset": "market", "lookback": 2},
        }
        digest = hashlib.sha256(encode(bound).encode()).hexdigest()

        def status(tool, args):
            assert tool == "nfp_run_status" and args == {"request_id": "r"}
            return {
                "schema": "nfp.peer-result.v1",
                "target": "nfp",
                "request_id": "r",
                "request_sha256": digest,
                "status": "completed",
                "result": {"evidence": "retained"},
            }

        p.call = status
        assert c.reconcile("r")["state"] == "completed"
        assert c.get("r")["result"]["evidence"] == "retained"
        assert len(p.calls) == 1
    finally:
        c.close()


def test_mismatched_reconciliation_remains_unknown(tmp_path):
    p = Peer()
    c = Controller({"nfp": p}, tmp_path / "os.db")
    try:
        p.fail = True
        c.submit("nfp", "backtest", {"dataset": "market", "lookback": 2}, "r")
        p.call = lambda *a: {
            "schema": "nfp.peer-result.v1",
            "target": "nfp",
            "request_id": "r",
            "request_sha256": "0" * 64,
            "status": "completed",
            "result": {},
        }
        with pytest.raises(ValueError):
            c.reconcile("r")
        assert c.get("r")["state"] == "outcome_unknown"
    finally:
        c.close()


def test_state_lock_is_database_scoped_and_released(tmp_path):
    from notations_os.state import StateLock

    path = tmp_path / "state.db"
    with StateLock(path):
        with pytest.raises(OSError):
            with StateLock(path):
                pass
    with StateLock(path):
        pass


def test_create_only_consistent_backup(tmp_path):
    from notations_os.state import backup

    c = Controller({"nfp": Peer()}, tmp_path / "state.db")
    try:
        c.submit("nfp", "capabilities", {}, "r")
        dest = tmp_path / "backup.db"
        backup(c, dest)
        with pytest.raises(FileExistsError):
            backup(c, dest)
        restored = Controller({"nfp": Peer()}, dest)
        try:
            assert restored.get("r") == c.get("r")
        finally:
            restored.close()
    finally:
        c.close()


def test_native_lock_recovers_after_process_is_killed(tmp_path):
    import subprocess
    import sys
    from notations_os.state import StateLock

    path = tmp_path / "state.db"
    code = (
        "import sys,time; from notations_os.state import StateLock; "
        "lock=StateLock(sys.argv[1]); lock.__enter__(); print('locked',flush=True); time.sleep(20)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", code, str(path)],
        stdout=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        assert process.stdout.readline().strip() == b"locked"
        with pytest.raises(OSError):
            with StateLock(path):
                pass
    finally:
        process.kill()
        process.wait(timeout=5)
        process.stdout.close()
    with StateLock(path):
        pass
