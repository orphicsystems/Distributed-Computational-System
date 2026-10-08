"""Local-only operator interface. No network peers, accounts or live execution."""

import argparse
import hmac
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import urlsplit

from .control import Controller
from .peer import StdioPeer, parse
from .state import StateLock

STATIC = Path(__file__).parent / "static"


def create_demo(destination):
    """Create new synthetic evidence using the existing domain constructors."""
    from ciw.agent_mcp import demo_config
    from nfp.contracts import Instrument, Bar, Dataset, plain

    destination = Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    now = int(time.time())
    data = Dataset(
        Instrument("kraken", "BTC", "USD", "spot", {"pair": "XBTUSD"}),
        tuple(
            Bar(now - 300 + i * 60, now - 240 + i * 60, str(price), str(price), True)
            for i, price in enumerate([100, 110, 120, 90, 80])
        ),
        "notations-os:synthetic-demo",
        "synthetic",
        now,
    )
    (destination / "market.json").write_text(json.dumps(plain(data)), encoding="utf-8")
    ncp_profile = demo_config(destination / "ncp")
    config = {
        "schema": "notations-os.config.v1",
        "database": "os.sqlite",
        "peers": {
            "nfp": {
                "command": [
                    sys.executable,
                    "-m",
                    "nfp.mcp",
                    "--dataset",
                    str(destination / "market.json"),
                    "--audit",
                    str(destination / "nfp" / "events.jsonl"),
                ]
            },
            "ncp": {
                "command": [
                    sys.executable,
                    "-m",
                    "notations_os.ncp_peer",
                    "--profile",
                    str(ncp_profile),
                ]
            },
        },
    }
    path = destination / "os.json"
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path


def read_config(path):
    path = Path(path).resolve(strict=True)
    with path.open("rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("Configuration budget exceeded")
    config = parse(raw)
    if (
        type(config) is not dict
        or set(config) != {"schema", "database", "peers"}
        or config["schema"] != "notations-os.config.v1"
        or type(config["database"]) is not str
        or not config["database"]
        or type(config["peers"]) is not dict
        or not config["peers"]
        or set(config["peers"]) - {"nfp", "ncp"}
    ):
        raise ValueError("Invalid operator configuration")
    return path, config


def config_database(path):
    path, config = read_config(path)
    return (path.parent / config["database"]).resolve()


def from_config(path):
    path, config = read_config(path)
    peers = {}
    try:
        for name, binding in config["peers"].items():
            if type(binding) is not dict or set(binding) != {"command"}:
                raise ValueError("Invalid peer binding")
            tools = (
                {
                    "nfp_capabilities",
                    "nfp_market_data",
                    "nfp_portfolio",
                    "nfp_run",
                    "nfp_run_status",
                }
                if name == "nfp"
                else {"net_capabilities", "net_inspect", "net_execute"}
            )
            peers[name] = StdioPeer(binding["command"], tools)
        return Controller(peers, path.parent / config["database"]), peers
    except BaseException:
        for peer in peers.values():
            peer.close()
        raise


def make_server(controller, port=0):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # Do not log request bodies, tokens or domain data.

        def _guard(self, mutation=False):
            expected = f"127.0.0.1:{self.server.server_address[1]}"
            if self.headers.get("Host") != expected:
                return False
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + expected:
                return False
            if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
                return False
            if mutation:
                token = self.headers.get("X-Notations-CSRF", "")
                return hmac.compare_digest(token, self.server.csrf)
            return True

        def _send(self, status, value, content_type="application/json"):
            if content_type == "application/json":
                raw = json.dumps(value, allow_nan=False).encode()
            else:
                raw = value if isinstance(value, bytes) else value.encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type + "; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self._guard():
                return self._send(403, {"error": "Local same-origin access required"})
            path = urlsplit(self.path).path
            if path == "/":
                html = (STATIC / "index.html").read_text(encoding="utf-8")
                return self._send(
                    200, html.replace("CSRF_PLACEHOLDER", self.server.csrf), "text/html"
                )
            if path in {"/app.js", "/style.css"}:
                mime = "application/javascript" if path.endswith(".js") else "text/css"
                return self._send(200, (STATIC / path[1:]).read_bytes(), mime)
            if path == "/api/overview":
                return self._send(200, controller.overview())
            return self._send(404, {"error": "Unknown route"})

        def do_POST(self):
            if not self._guard(mutation=True):
                return self._send(403, {"error": "Local operator session required"})
            try:
                if (
                    self.headers.get("Content-Type") != "application/json"
                    or self.headers.get("Transfer-Encoding") is not None
                ):
                    raise ValueError("Require bounded JSON")
                size = int(self.headers.get("Content-Length", "-1"))
                if not 0 < size <= 65536:
                    raise ValueError("Body exceeds bounds")
                self.connection.settimeout(5)
                value = parse(self.rfile.read(size))
                if type(value) is not dict:
                    raise ValueError("Require an object")
                if self.path == "/api/run":
                    if set(value) != {"system", "operation", "arguments", "request_id"}:
                        raise ValueError("Invalid request fields")
                    result = controller.submit(**value)
                elif self.path == "/api/pause":
                    if set(value) != {"paused"}:
                        raise ValueError("Invalid pause fields")
                    result = controller.set_paused(value["paused"])
                else:
                    return self._send(404, {"error": "Unknown route"})
                return self._send(200, result)
            except (ValueError, TypeError, KeyError, RecursionError):
                return self._send(
                    400,
                    {
                        "error": "Request refused: check fields, pause state and request ID."
                    },
                )
            except Exception:
                return self._send(
                    503,
                    {
                        "error": "Outcome not established. Keep the same request ID and inspect history."
                    },
                )

    server = HTTPServer(("127.0.0.1", port), Handler)
    server.csrf = secrets.token_urlsafe(32)
    return server


def main():
    parser = argparse.ArgumentParser(
        description="NotationsOS local paper/research interface"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    demo = sub.add_parser("demo", help="Create a new synthetic NFP/NCP configuration")
    demo.add_argument("--output-dir", type=Path, required=True)
    serve = sub.add_parser(
        "serve", help="Start the local interface and configured peer processes"
    )
    serve.add_argument("--config", type=Path, required=True)
    serve.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.command == "demo":
        print(create_demo(args.output_dir))
        return 0
    # Exclusive lifetime lock protects one operator configuration from duplicate hosts.
    lock = StateLock(config_database(args.config))
    lock.__enter__()
    controller, peers, server = None, {}, None
    try:
        controller, peers = from_config(args.config)
        server = make_server(controller, args.port)
        print(f"NotationsOS: http://127.0.0.1:{server.server_address[1]}", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if server:
            server.server_close()
        if controller:
            controller.close()
        for peer in peers.values():
            peer.close()
        lock.__exit__(None, None, None)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
