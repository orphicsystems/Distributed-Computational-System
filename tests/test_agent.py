import pytest
from notations_os.control import Controller
from test_control import Peer


def host(control, tools=None, systems=None):
    from notations_os.mcp import AgentHost

    return AgentHost(
        control,
        {
            "schema": "notations-os.grant.v1",
            "principal": "research-agent",
            "systems": systems or ["nfp"],
            "tools": tools or ["os_status", "os_run_status", "os_nfp_backtest"],
        },
    )


def test_agent_tools_grants_and_machine_readable_contracts(tmp_path):
    c = Controller({"nfp": Peer(), "ncp": Peer()}, tmp_path / "os.db")
    try:
        h = host(c)
        catalog = {d["name"]: d for d in h.descriptions()}
        assert set(catalog) == {
            "os_capabilities",
            "os_status",
            "os_run_status",
            "os_nfp_backtest",
        }
        for item in catalog.values():
            assert item["inputSchema"]["additionalProperties"] is False
            assert item["outputSchema"]["type"] == "object"
        assert h.call("os_capabilities", {})["data"]["principal"] == "research-agent"
        for name, args in [
            ("os_pause", {"paused": True}),
            ("os_ncp_analyze", {}),
            ("os_approve", {}),
            ("os_nfp_backtest", {"principal": "operator"}),
        ]:
            assert h.call(name, args)["status"] == "refused"
        assert not c.peers["nfp"].calls
    finally:
        c.close()


def test_agent_submission_is_prompt_and_busy_peer_cannot_starve_control(tmp_path):
    from test_resilience import HeldPeer

    p = HeldPeer()
    c = Controller({"nfp": p}, tmp_path / "os.db")
    h = host(c, ["os_nfp_backtest", "os_run_status", "os_pause", "os_status"])
    args = {"dataset": "market", "lookback": 2, "request_id": "slow"}
    try:
        r = h.call("os_nfp_backtest", args)
        assert r["status"] == "accepted"
        assert p.entered.wait(1)
        assert h.call("os_pause", {"paused": True})["data"]["paused"]
        assert h.call("os_run_status", {"request_id": "slow"})["data"]["in_flight"]
        assert (
            h.call("os_nfp_backtest", args)["data"]["receipt"]["request_id"] == "slow"
        )
        assert (
            h.call("os_nfp_backtest", dict(args, request_id="new"))["status"]
            == "refused"
        )
        assert len(p.calls) == 1
    finally:
        p.release.set()
        c.close()


def test_agent_evidence_scope_and_paginated_history(tmp_path):
    c = Controller({"nfp": Peer(), "ncp": Peer()}, tmp_path / "os.db")
    try:
        c.submit("ncp", "capabilities", {}, "private-ncp")
        for i in range(3):
            c.submit("nfp", "capabilities", {}, "r" + str(i))
        h = host(c, ["os_runs", "os_run_status", "os_status"])
        assert (
            h.call("os_run_status", {"request_id": "private-ncp"})["status"]
            == "refused"
        )
        status = h.call("os_status", {})["data"]
        assert [s["id"] for s in status["systems"]] == ["nfp"]
        first = h.call("os_runs", {"before": None, "limit": 2})["data"]
        second = h.call("os_runs", {"before": first["next_before"], "limit": 2})["data"]
        assert {r["request_id"] for r in first["runs"] + second["runs"]} == {
            "r0",
            "r1",
            "r2",
        }
        assert second["next_before"] is None
    finally:
        c.close()


def test_invalid_grant_fails_closed(tmp_path):
    from notations_os.mcp import AgentHost

    c = Controller({"nfp": Peer()}, tmp_path / "os.db")
    try:
        for change in [
            {"tools": ["*"]},
            {"systems": ["ncp"]},
            {"principal": ""},
            {"extra": True},
            {"tools": ["os_ncp_analyze"]},
        ]:
            grant = {
                "schema": "notations-os.grant.v1",
                "principal": "a",
                "systems": ["nfp"],
                "tools": ["os_status"],
            }
            grant.update(change)
            with pytest.raises(ValueError):
                AgentHost(c, grant)
    finally:
        c.close()


def test_mcp_client_process_routes_both_peers_without_terminal_interaction(
    tmp_path, monkeypatch
):
    import json
    import sys
    import time
    from notations_os.app import create_demo
    from notations_os.peer import StdioPeer

    config = create_demo(tmp_path / "agent-demo")
    grant = tmp_path / "grant.json"
    names = [
        "os_capabilities",
        "os_status",
        "os_nfp_backtest",
        "os_nfp_evaluate",
        "os_nfp_propose",
        "os_nfp_gate",
        "os_nfp_portfolio",
        "os_nfp_cancel",
        "os_ncp_analyze",
        "os_run_status",
        "os_pause",
    ]
    grant.write_text(
        json.dumps(
            {
                "schema": "notations-os.grant.v1",
                "principal": "test-agent",
                "systems": ["nfp", "ncp"],
                "tools": names,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("NOTATIONS_OS_CONFIG", str(config))
    monkeypatch.setenv("NOTATIONS_OS_GRANT", str(grant))
    client = StdioPeer(
        [
            sys.executable,
            "-m",
            "notations_os.mcp",
        ],
        names,
    )

    def completed(tool, args):
        result = client.call(tool, args)
        assert result["status"] in {"accepted", "ok"}
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            state = client.call("os_run_status", {"request_id": args["request_id"]})[
                "data"
            ]
            if not state["in_flight"]:
                assert state["receipt"]["state"] == "completed", state
                return state["receipt"]["result"]
            time.sleep(0.02)
        pytest.fail("MCP work did not settle")

    try:
        assert (
            client.call("os_capabilities", {})["data"]["application"] == "NotationsOS"
        )
        result = completed(
            "os_nfp_backtest",
            {"request_id": "finance", "dataset": "market", "lookback": 2},
        )
        assert result["final_equity"] == "959.599960"
        evaluation_args = dict(
            request_id="evaluation",
            dataset="market",
            lookback=2,
            evaluation_start=2,
            window_bars=2,
            fee_bps=10,
            slippage_bps=10,
            research_cost="3",
        )
        evaluation = completed("os_nfp_evaluate", evaluation_args)
        assert evaluation["schema"] == "nfp.evaluation.v1"
        assert len(evaluation["windows"]) == 2
        assert completed("os_nfp_evaluate", evaluation_args) == evaluation
        proposal = completed(
            "os_nfp_propose",
            {"request_id": "proposal", "dataset": "market", "quantity": "1"},
        )
        gate = completed(
            "os_nfp_gate",
            {"request_id": "gate", "proposal_id": proposal["proposal_id"]},
        )
        assert gate["status"] == "pending_approval"
        info = completed("os_nfp_portfolio", {"request_id": "portfolio"})
        assert info["reserved_notional"] == "80"
        completed(
            "os_nfp_cancel",
            {"request_id": "cancel", "proposal_id": proposal["proposal_id"]},
        )
        result = completed(
            "os_ncp_analyze",
            {"request_id": "engineering", "source": "source", "graph": "baseline"},
        )
        assert result["status"] == "completed"
        client.call("os_pause", {"paused": True})
    finally:
        client.close()
    client = StdioPeer(
        [
            sys.executable,
            "-m",
            "notations_os.mcp",
        ],
        names,
    )
    try:
        assert client.call("os_status", {})["data"]["paused"]
        assert (
            client.call("os_run_status", {"request_id": "evaluation"})["data"][
                "receipt"
            ]["result"]
            == evaluation
        )
        records = [
            json.loads(line)
            for line in (config.parent / "nfp" / "events.jsonl")
            .read_text()
            .splitlines()
        ]
        assert sum(r["event"]["kind"] == "evaluation" for r in records) == 1
        assert (
            client.call("os_run_status", {"request_id": "finance"})["data"]["receipt"][
                "state"
            ]
            == "completed"
        )
    finally:
        client.close()


def test_oversized_evidence_is_retained_but_not_emitted_as_unbounded_mcp(tmp_path):
    p = Peer()
    p.call = lambda *a: {"large": "x" * 450000}
    c = Controller({"nfp": p}, tmp_path / "os.db")
    try:
        c.submit("nfp", "capabilities", {}, "large")
        h = host(c)
        result = h.call("os_run_status", {"request_id": "large"})
        assert result["status"] == "refused"
        assert result["data"]["code"] == "evidence_exceeds_response_budget"
        assert len(c.get("large")["result"]["large"]) == 450000
    finally:
        c.close()


def test_pause_records_bound_actor_without_model_impersonation(tmp_path):
    c = Controller({"nfp": Peer()}, tmp_path / "os.db")
    try:
        h = host(c, ["os_pause"])
        assert (
            h.call("os_pause", {"paused": True, "principal": "forged"})["status"]
            == "refused"
        )
        assert h.call("os_pause", {"paused": True})["status"] == "ok"
        row = c.db.execute("SELECT principal,action FROM control_events").fetchone()
        assert row == ("research-agent", "pause")
    finally:
        c.close()


def test_every_checked_in_research_grant_tool_has_complete_schema(tmp_path):
    import json
    from pathlib import Path
    from notations_os.mcp import AgentHost

    grant = json.loads(
        (Path(__file__).parents[1] / "examples" / "research-grant.json").read_text()
    )
    c = Controller({"nfp": Peer(), "ncp": Peer()}, tmp_path / "os.db")
    try:
        host = AgentHost(c, grant)
        catalog = host.descriptions()
        assert {tool["name"] for tool in catalog} == set(grant["tools"])
        for tool in catalog:
            result = host.call(tool["name"], {"unexpected": True})
            assert result["status"] == "refused"
            assert host.mcp_result(tool["name"], result)["isError"]
    finally:
        c.close()


@pytest.mark.parametrize(
    "field,value",
    [
        ("fee_bps", True),
        ("window_bars", 0),
        ("evaluation_start", 1),
        ("research_cost", "-1"),
    ],
)
def test_evaluation_grant_and_boundary(tmp_path, field, value):
    c = Controller({"nfp": Peer()}, tmp_path / "os.db")
    args = dict(
        dataset="market",
        lookback=2,
        evaluation_start=2,
        window_bars=2,
        fee_bps=10,
        slippage_bps=10,
        research_cost="3",
        request_id="eval",
    )
    try:
        assert host(c).call("os_nfp_evaluate", args)["status"] == "refused"
        h = host(c, ["os_nfp_evaluate", "os_run_status"])
        tool = next(t for t in h.descriptions() if t["name"] == "os_nfp_evaluate")
        assert set(tool["inputSchema"]["required"]) == set(args)
        assert (
            h.call("os_nfp_evaluate", dict(args, **{field: value}))["status"]
            == "refused"
        )
        assert not c.peers["nfp"].calls
    finally:
        c.close()
