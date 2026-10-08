"""OS-owned routing receipts. Domain state and authority remain with each peer."""

import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading

ROUTES = {
    "nfp": {
        "capabilities": ("nfp_capabilities", set(), True),
        "market_data": ("nfp_market_data", {"dataset"}, True),
        "backtest": ("nfp_backtest", {"dataset", "lookback"}, False),
        "propose": ("nfp_propose", {"dataset", "quantity"}, False),
        "gate": ("nfp_gate", {"proposal_id"}, False),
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
        self.db.commit()

    def close(self):
        self.db.close()

    def _paused(self):
        return bool(
            self.db.execute("SELECT value FROM settings WHERE key='paused'").fetchone()[
                0
            ]
        )

    def set_paused(self, paused):
        if type(paused) is not bool:
            raise ValueError("Pause must be a boolean")
        with self.lock, self.db:
            self.db.execute(
                "UPDATE settings SET value=? WHERE key='paused'", (int(paused),)
            )
        return {"paused": paused}

    def overview(self):
        with self.lock:
            rows = self.db.execute(
                "SELECT response FROM runs ORDER BY rowid DESC LIMIT 50"
            ).fetchall()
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

    def submit(self, system, operation, arguments, request_id):
        identifier(request_id)
        if type(system) is not str or system not in self.peers:
            raise ValueError("System is not bound")
        if type(operation) is not str or operation not in ROUTES[system]:
            raise ValueError("Operation is outside this system's authority")
        tool, fields, read_only = ROUTES[system][operation]
        if type(arguments) is not dict or set(arguments) != fields:
            raise ValueError("Unexpected or missing arguments")
        for key, value in arguments.items():
            if key == "lookback":
                if type(value) is not int or not 2 <= value <= 9999:
                    raise ValueError("Lookback must be 2..9999")
            elif key == "quantity":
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
            if self._paused() and not read_only:
                raise ValueError("New work is paused")
            if self.db.execute("SELECT COUNT(*) FROM runs").fetchone()[0] >= 5000:
                raise ValueError("Run budget exhausted; operator archival required")
            receipt = {
                "schema": "notations-os.run.v1",
                "request_id": request_id,
                "request_sha256": request_hash,
                "system": system,
                "operation": operation,
                "state": "outcome_unknown",
                "result": None,
                "note": "Dispatch may have occurred; do not automatically repeat.",
            }
            # Commit uncertainty BEFORE dispatch. A crash cannot turn into an automatic retry.
            with self.db:
                self.db.execute(
                    "INSERT INTO runs VALUES (?,?,?,?)",
                    (request_id, raw, request_hash, encode(receipt)),
                )
            try:
                if operation in {"propose", "analyze"}:
                    attempt = (
                        "os-" + hashlib.sha256(request_id.encode()).hexdigest()
                        if system == "ncp"
                        else request_id
                    )
                    arguments["attempt"] = attempt
                    receipt["peer_attempt"] = attempt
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
            with self.db:
                self.db.execute(
                    "UPDATE runs SET response=? WHERE id=?",
                    (encode(receipt), request_id),
                )
            return json.loads(encode(receipt))
