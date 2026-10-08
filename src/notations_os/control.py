"""OS-owned routing receipts. Domain state and authority remain with each peer."""

import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
import time

ROUTES = {
    "nfp": {
        "capabilities": ("nfp_capabilities", set(), True),
        "market_data": ("nfp_market_data", {"dataset"}, True),
        "backtest": ("nfp_backtest", {"dataset", "lookback"}, False),
        "evaluate": (
            "nfp_evaluate",
            {
                "dataset",
                "lookback",
                "evaluation_start",
                "window_bars",
                "fee_bps",
                "slippage_bps",
                "research_cost",
            },
            False,
        ),
        "propose": ("nfp_propose", {"dataset", "quantity"}, False),
        "gate": ("nfp_gate", {"proposal_id"}, False),
        "portfolio": ("nfp_portfolio", set(), True),
        "cancel": ("nfp_cancel", {"proposal_id"}, False),
    },
    "ncp": {
        "capabilities": ("net_capabilities", set(), True),
        "inspect": ("net_inspect", {"artifact"}, True),
        "analyze": ("net_execute", {"source", "graph"}, False),
    },
}


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def identifier(value):
    if type(value) is not str or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", value):
        raise ValueError("Require a bounded identifier")
    return value


class ToolRefused(ValueError):
    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result


class Controller:
    def __init__(self, peers, database):
        if not peers or set(peers) - ROUTES.keys():
            raise ValueError("Only explicitly bound NFP/NCP peers are supported")
        self.peers = dict(peers)
        self.lock = threading.RLock()
        self.active = {}
        self.closing = False
        path = Path(database)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False, timeout=2)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value INTEGER NOT NULL)"
        )
        self.db.execute("INSERT OR IGNORE INTO settings VALUES ('paused', 0)")
        self.db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, request TEXT NOT NULL, request_hash TEXT NOT NULL,
            response TEXT NOT NULL)""")
        self.db.execute("""CREATE TABLE IF NOT EXISTS control_events (
            id INTEGER PRIMARY KEY, principal TEXT NOT NULL, action TEXT NOT NULL,
            at INTEGER NOT NULL, value TEXT NOT NULL)""")
        self.db.commit()
        if self.db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            self.db.close()
            raise ValueError("OS database integrity failure")

    def close(self):
        with self.lock:
            self.closing = True
            workers = list(self.active.values())
        for worker in workers:
            if worker is not threading.current_thread():
                worker.join(timeout=35)
                if worker.is_alive():
                    raise RuntimeError("Peer did not stop; evidence database kept open")
        with self.lock:
            self.db.close()

    def _paused(self):
        return bool(
            self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[
                0
            ]
        )

    def set_paused(self, paused, principal="local-operator"):
        identifier(principal)
        if type(paused) is not bool:
            raise ValueError("Pause must be a boolean")
        with self.lock, self.db:
            if (
                self.db.execute("SELECT COUNT(*) FROM control_events").fetchone()[0]
                >= 10000
            ):
                raise ValueError("Control audit budget exhausted")
            self.db.execute(
                "INSERT INTO control_events(principal,action,at,value) VALUES (?,?,?,?)",
                (principal, "pause", int(time.time()), encode({"paused": paused})),
            )
            self.db.execute(
                "UPDATE settings SET value=? WHERE key='paused'", (int(paused),)
            )
        return {"paused": paused}

    def overview(self, include_runs=True):
        with self.lock:
            rows = (
                self.db.execute(
                    "SELECT response FROM runs ORDER BY rowid DESC LIMIT 50"
                ).fetchall()
                if include_runs
                else []
            )
            return {
                "schema": "notations-os.overview.v1",
                "mode": "paper/research",
                "paused": self._paused(),
                "approval_granting": False,
                "live_execution": False,
                "systems": [
                    {
                        "id": name,
                        "operations": list(ROUTES[name]),
                        "connected": getattr(peer, "connected", True),
                    }
                    for name, peer in self.peers.items()
                ],
                "runs": [json.loads(row[0]) for row in rows],
            }

    def get(self, request_id):
        identifier(request_id)
        with self.lock:
            row = self.db.execute(
                "SELECT response FROM runs WHERE id=?", (request_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Unknown run")
            return json.loads(row[0])

    def submit(
        self,
        system,
        operation,
        arguments,
        request_id,
        *,
        background=False,
        principal="local-operator",
    ):
        identifier(principal)
        identifier(request_id)
        if type(system) is not str or system not in self.peers:
            raise ValueError("System is not bound")
        if type(operation) is not str or operation not in ROUTES[system]:
            raise ValueError("Operation is outside this system's authority")
        tool, fields, read_only = ROUTES[system][operation]
        if type(arguments) is not dict or set(arguments) != fields:
            raise ValueError("Unexpected or missing arguments")
        for key, value in arguments.items():
            if key in {
                "lookback",
                "evaluation_start",
                "window_bars",
                "fee_bps",
                "slippage_bps",
            }:
                limits = {
                    "lookback": (2, 9999),
                    "evaluation_start": (2, 9999),
                    "window_bars": (1, 10000),
                    "fee_bps": (0, 1000),
                    "slippage_bps": (0, 1000),
                }
                low, high = limits[key]
                if type(value) is not int or not low <= value <= high:
                    raise ValueError("Invalid bounded research parameter: " + key)
            elif key in {"quantity", "research_cost"}:
                if type(value) is not str or not re.fullmatch(
                    r"(0|[1-9][0-9]{0,11})(\.[0-9]{1,8})?", value
                ):
                    raise ValueError("Quantity must be a bounded decimal string")
            else:
                identifier(value)
        request = {"system": system, "operation": operation, "arguments": arguments}
        raw = encode(request)
        arguments = json.loads(raw)["arguments"]
        request_hash = hashlib.sha256(raw.encode()).hexdigest()
        with self.lock:
            row = self.db.execute(
                "SELECT request_hash,response FROM runs WHERE id=?", (request_id,)
            ).fetchone()
            if row:
                if row[0] != request_hash:
                    raise ValueError("Request ID already belongs to different input")
                return json.loads(row[1])
            if self.closing:
                raise ValueError("Host is shutting down")
            if background and any(
                self.get(key)["system"] == system for key in self.active
            ):
                raise ValueError("Peer busy; inspect the existing run before new work")
            if self._paused() and not read_only:
                raise ValueError("New work is paused")
            if self.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] >= 5000:
                raise ValueError("Run budget exhausted; operator archival required")
            receipt = {
                "schema": "notations-os.run.v1",
                "principal": principal,
                "created_at": int(time.time()),
                "request_id": request_id,
                "request_sha256": request_hash,
                "system": system,
                "operation": operation,
                "state": "outcome_unknown",
                "result": None,
                "note": "Dispatch may have occurred; do not automatically repeat.",
            }
            if operation in {"propose", "analyze"}:
                attempt = (
                    "os-" + hashlib.sha256(request_id.encode()).hexdigest()
                    if system == "ncp"
                    else request_id
                )
                arguments["attempt"] = attempt
                receipt["peer_attempt"] = attempt
            if system == "nfp" and not read_only:
                receipt["peer_request_sha256"] = hashlib.sha256(
                    encode(
                        {
                            "target": "nfp",
                            "request_id": request_id,
                            "operation": tool,
                            "arguments": arguments,
                        }
                    ).encode()
                ).hexdigest()
            # Commit uncertainty BEFORE dispatch. A crash cannot turn into an automatic retry.
            with self.db:
                self.db.execute(
                    "INSERT INTO runs VALUES (?,?,?,?)",
                    (request_id, raw, request_hash, encode(receipt)),
                )
            worker = threading.Thread(
                target=self._work,
                args=(system, tool, arguments, request_id, read_only, receipt),
                daemon=True,
            )
            self.active[request_id] = (
                worker if background else threading.current_thread()
            )
            if background:
                snapshot = json.loads(encode(receipt))
                worker.start()
                return snapshot
        return self._work(system, tool, arguments, request_id, read_only, receipt)

    def _work(self, system, tool, arguments, request_id, read_only, receipt):
        try:
            return self._dispatch(
                system, tool, arguments, request_id, read_only, receipt
            )
        finally:
            with self.lock:
                self.active.pop(request_id, None)

    def _dispatch(self, system, tool, arguments, request_id, read_only, receipt):
        try:
            if system == "nfp" and not read_only:
                response = self.peers[system].call(
                    "nfp_run",
                    {
                        "target": "nfp",
                        "request_id": request_id,
                        "operation": tool,
                        "arguments": arguments,
                    },
                )
                if (
                    type(response) is not dict
                    or response.get("schema") != "nfp.peer-result.v1"
                    or response.get("request_sha256") != receipt["peer_request_sha256"]
                    or (
                        response.get("status") == "completed"
                        and type(response.get("result")) is not dict
                    )
                    or response.get("target") != "nfp"
                    or response.get("request_id") != request_id
                    or response.get("status")
                    not in {"completed", "refused", "outcome_unknown"}
                ):
                    raise RuntimeError("Peer response identity/status mismatch")
                receipt["state"] = response["status"]
                receipt["result"] = response.get("result")
                if response.get("error"):
                    receipt["note"] = response["error"]
            else:
                response = self.peers[system].call(tool, arguments)
                if type(response) is not dict:
                    raise RuntimeError("Peer result must be an object")
                receipt.update(state="completed", result=response)
            if len(encode(receipt).encode()) > 1024 * 1024:
                raise RuntimeError("Peer result budget exceeded")
            if receipt["state"] == "completed":
                receipt["note"] = (
                    "Request completed; result is evidence, not authorization."
                )
        except ToolRefused as exc:
            receipt.update(state="refused", result=exc.result, note=str(exc)[:500])
        except Exception as exc:
            receipt.update(
                state="outcome_unknown",
                result=None,
                note=type(exc).__name__
                + ": outcome not established; inspect peer evidence.",
            )
        receipt["finished_at"] = int(time.time())
        with self.lock, self.db:
            self.db.execute(
                "UPDATE runs SET response=? WHERE id=?",
                (encode(receipt), request_id),
            )
        return json.loads(encode(receipt))

    def in_flight(self, request_id):
        with self.lock:
            return request_id in self.active

    def history(self, systems, before=None, limit=20):
        if type(limit) is not int or not 1 <= limit <= 50:
            raise ValueError("History limit must be 1..50")
        if before is not None and (
            type(before) is not int or not 1 <= before <= 2**53 - 1
        ):
            raise ValueError("Invalid history cursor")
        with self.lock:
            placeholders = ",".join("?" for _ in systems)
            rows = self.db.execute(
                "SELECT rowid,json_remove(response,'$.result','$.note') FROM runs WHERE rowid<? "
                "AND json_extract(response,'$.system') IN ("
                + placeholders
                + ") ORDER BY rowid DESC LIMIT ?",
                (
                    before if before is not None else 2**53 - 1,
                    *sorted(systems),
                    limit + 1,
                ),
            ).fetchall()
        selected = [(cursor, json.loads(raw)) for cursor, raw in rows]
        return {
            "runs": [
                {k: v for k, v in r.items() if k not in {"result", "note"}}
                for _, r in selected[:limit]
            ],
            "next_before": selected[limit - 1][0] if len(selected) > limit else None,
        }

    def reconcile(self, request_id):
        with self.lock:
            receipt = self.get(request_id)
            if request_id in self.active:
                raise ValueError("Run still in progress")
            if receipt["state"] != "outcome_unknown":
                return receipt
            if receipt["system"] != "nfp" or not receipt.get("peer_request_sha256"):
                raise ValueError("This receipt requires manual peer evidence review")
        response = self.peers["nfp"].call("nfp_run_status", {"request_id": request_id})
        if (
            type(response) is not dict
            or response.get("schema") != "nfp.peer-result.v1"
            or response.get("target") != "nfp"
            or response.get("request_id") != request_id
            or response.get("request_sha256") != receipt["peer_request_sha256"]
            or response.get("status") not in {"completed", "refused", "outcome_unknown"}
        ):
            raise ValueError("Peer evidence does not match retained request")
        if (
            response["status"] == "completed"
            and type(response.get("result")) is not dict
        ):
            raise ValueError("Missing completed evidence")
        if len(encode(response).encode()) > 1024 * 1024:
            raise ValueError("Peer evidence exceeds budget")
        receipt.update(
            state=response["status"],
            result=response.get("result"),
            reconciled_at=int(time.time()),
            note="Recovered from matched peer evidence; no redispatch",
        )
        with self.lock, self.db:
            self.db.execute(
                "UPDATE runs SET response=? WHERE id=?", (encode(receipt), request_id)
            )
        return json.loads(encode(receipt))
