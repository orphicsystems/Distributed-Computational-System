import http.client
import json
import sys
import threading
import pytest

from notations_os.app import make_server, from_config, create_demo
from notations_os.peer import StdioPeer


def test_real_peer_processes_through_os_and_restart(tmp_path):
    config = create_demo(tmp_path / "demo")
    control, peers = from_config(config)
    try:
        info = control.submit("nfp", "capabilities", {}, "cap")
        assert info["result"]["mode"] == "paper"
        run = control.submit(
            "nfp", "backtest", {"dataset": "market", "lookback": 2}, "finance"
        )
        assert run["state"] == "completed"
        assert run["result"]["final_equity"] == "959.599960"
        proposal = control.submit(
            "nfp", "propose", {"dataset": "market", "quantity": "1"}, "proposal"
        )
        assert proposal["result"]["status"] == "pending_approval"
        gate = control.submit(
            "nfp", "gate", {"proposal_id": proposal["result"]["proposal_id"]}, "gate"
        )
        assert gate["result"]["status"] == "pending_approval"
        ncp = control.submit(
            "ncp",
            "analyze",
            {"source": "source", "graph": "baseline"},
            "6174416d-f279-43d3-9895-c48ef8976283",
        )
        assert ncp["state"] == "completed", ncp["result"]
        assert ncp["result"]["status"] == "completed"
        control.set_paused(True)
    finally:
        control.close()
        for peer in peers.values():
            peer.close()
    control, peers = from_config(config)
    try:
        assert control.overview()["paused"]
        assert control.get("finance") == run
        assert (
            control.submit(
                "ncp",
                "analyze",
                {"source": "source", "graph": "baseline"},
                "6174416d-f279-43d3-9895-c48ef8976283",
            )
            == ncp
        )
        assert (
            control.submit("ncp", "capabilities", {}, "inspect-resume")["state"]
            == "completed"
        )
    finally:
        control.close()
        for peer in peers.values():
            peer.close()


def test_http_origin_csrf_and_ui(tmp_path):
    config = create_demo(tmp_path / "demo")
    control, peers = from_config(config)
    server = make_server(control, port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_address[1]

    def call(method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request(method, path, body=body, headers=headers or {})
        response = conn.getresponse()
        result = response.status, response.read(), dict(response.getheaders())
        conn.close()
        return result

    try:
        status, page, headers = call("GET", "/")
        assert status == 200 and b"Financial research" in page
        assert "default-src 'self'" in headers["Content-Security-Policy"]
        assert call("GET", "/api/overview", headers={"Host": "evil.example"})[0] == 403
        assert (
            call("GET", "/api/overview", headers={"Origin": "https://evil.example"})[0]
            == 403
        )
        assert (
            call("GET", "/api/overview", headers={"Sec-Fetch-Site": "cross-site"})[0]
            == 403
        )
        assert (
            call(
                "POST",
                "/api/pause",
                '{"paused":true}',
                {"Content-Type": "application/json"},
            )[0]
            == 403
        )
        good = {"Content-Type": "application/json", "X-Notations-CSRF": server.csrf}
        assert call("POST", "/api/pause", '{"paused":true}', good)[0] == 200
        assert control.overview()["paused"]
        assert (
            call("POST", "/api/pause", '{"paused":false,"paused":true}', good)[0] == 400
        )
        assert (
            call(
                "POST",
                "/api/run",
                '{"system":"nfp","operation":"approve","arguments":{},"request_id":"x"}',
                good,
            )[0]
            == 400
        )
        assert call("GET", "/../../secret")[0] == 404
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        control.close()
        for peer in peers.values():
            peer.close()


def test_peer_timeout_and_malformed_handshake(tmp_path):
    script = tmp_path / "sleep.py"
    script.write_text("import time; time.sleep(5)")
    with pytest.raises(Exception):
        StdioPeer([sys.executable, str(script)], [], timeout=0.2)
    script.write_text('print(\'{"jsonrpc":"2.0","id":99,"result":{}}\')')
    with pytest.raises(ValueError):
        StdioPeer([sys.executable, str(script)], [], timeout=2)


def test_demo_is_create_only_and_commands_are_operator_bound(tmp_path):
    config = create_demo(tmp_path / "demo")
    with pytest.raises(FileExistsError):
        create_demo(config.parent)
    value = json.loads(config.read_text())
    value["peers"]["nfp"]["command"] = "python arbitrary.py"
    config.write_text(json.dumps(value))
    with pytest.raises(ValueError):
        from_config(config)


def test_failed_financial_peer_does_not_disable_engineering(tmp_path):
    config = create_demo(tmp_path / "demo")
    control, peers = from_config(config)
    try:
        peers["nfp"].close()
        result = control.submit(
            "nfp", "backtest", {"dataset": "market", "lookback": 2}, "offline"
        )
        assert result["state"] == "outcome_unknown"
        assert control.overview()["systems"][0]["connected"] is False
        ncp = control.submit(
            "ncp",
            "analyze",
            {"source": "source", "graph": "baseline"},
            "still-available",
        )
        assert ncp["state"] == "completed"
    finally:
        control.close()
        for peer in peers.values():
            peer.close()


def test_lost_os_response_recovers_actual_nfp_journal_without_second_backtest(tmp_path):
    config = create_demo(tmp_path / "reconcile")
    control, peers = from_config(config)
    original = peers["nfp"].call

    def lost(tool, args):
        original(tool, args)
        raise TimeoutError("Lost local acknowledgment")

    try:
        peers["nfp"].call = lost
        receipt = control.submit(
            "nfp", "backtest", {"dataset": "market", "lookback": 2}, "lost"
        )
        assert receipt["state"] == "outcome_unknown"
        peers["nfp"].call = original
        restored = control.reconcile("lost")
        assert restored["state"] == "completed"
        assert restored["result"]["final_equity"] == "959.599960"
        records = [
            json.loads(line)
            for line in (config.parent / "nfp" / "events.jsonl")
            .read_text()
            .splitlines()
        ]
        assert sum(r["event"]["kind"] == "backtest" for r in records) == 1
    finally:
        control.close()
        for peer in peers.values():
            peer.close()
