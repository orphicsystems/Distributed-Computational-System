"""Bounded MCP stdio client; launch bindings are trusted operator configuration."""

import json
from pathlib import Path
import queue
import subprocess
import threading
from .control import ToolRefused

LIMIT = 1024 * 1024


def parse(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def bad(_):
        raise ValueError("Non-finite JSON")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)


class StdioPeer:
    def __init__(self, command, required_tools, timeout=10):
        if (
            type(command) is not list
            or not command
            or len(command) > 32
            or any(
                type(arg) is not str or not arg or len(arg) > 4096 for arg in command
            )
            or not Path(command[0]).is_absolute()
        ):
            raise ValueError(
                "Require an explicit absolute executable and argument list"
            )
        if type(timeout) not in (int, float) or not 0 < timeout <= 30:
            raise ValueError("Invalid peer timeout")
        self.timeout = timeout
        self.sequence = 0
        self.lock = threading.Lock()
        self.connected = False
        self.process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            shell=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.connected = True
        try:
            hello = self._request(
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "notations-os", "version": "0.3.0"},
                },
            )
            if hello.get("protocolVersion") not in {"2025-11-25", "2025-06-18"}:
                raise ValueError("Unsupported peer protocol")
            self.process.stdin.write(
                b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n'
            )
            self.process.stdin.flush()
            catalog = self._request("tools/list", {})
            names = [t["name"] for t in catalog["tools"]]
            if len(names) != len(set(names)) or not set(required_tools) <= set(names):
                raise ValueError("Peer does not expose the required profile")
            self.tools = frozenset(
                required_tools
            )  # No authority from peer annotations.
        except BaseException:
            self.close()
            raise

    def close(self):
        self.connected = False
        if self.process.poll() is None:
            self.process.kill()
        try:
            self.process.wait(timeout=2)
        finally:
            for stream in (self.process.stdin, self.process.stdout):
                try:
                    stream.close()
                except (OSError, ValueError):
                    pass

    def _request(self, method, params):
        with self.lock:
            if not self.connected:
                raise ConnectionError("Peer is disconnected")
            self.sequence += 1
            message_id = self.sequence
            raw = (
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": message_id,
                        "method": method,
                        "params": params,
                    },
                    allow_nan=False,
                ).encode()
                + b"\n"
            )
            if len(raw) > LIMIT:
                raise ValueError("Request budget exceeded")
            received = queue.Queue(maxsize=1)

            def exchange():
                try:
                    self.process.stdin.write(raw)
                    self.process.stdin.flush()
                    line = self.process.stdout.readline(LIMIT + 1)
                    if not line or len(line) > LIMIT or not line.endswith(b"\n"):
                        raise ValueError(
                            "Missing, oversized or incomplete peer response"
                        )
                    response = parse(line)
                    if (
                        type(response) is not dict
                        or response.get("jsonrpc") != "2.0"
                        or type(response.get("id")) is not int
                        or response["id"] != message_id
                    ):
                        raise ValueError("Mismatched peer response")
                    if "error" in response:
                        raise ValueError("Peer protocol error")
                    if type(response.get("result")) is not dict:
                        raise ValueError("Invalid peer result")
                    received.put((response["result"], None))
                except Exception as exc:
                    received.put((None, exc))

            threading.Thread(target=exchange, daemon=True).start()
            try:
                value, error = received.get(timeout=self.timeout)
                if error:
                    raise error
                return value
            except BaseException:
                self.close()
                raise

    def call(self, tool, arguments):
        if tool not in self.tools:
            raise ValueError("Tool is outside operator binding")
        result = self._request("tools/call", {"name": tool, "arguments": arguments})
        value = result.get("structuredContent")
        if type(value) is not dict or type(result.get("isError", False)) is not bool:
            self.close()
            raise ValueError("Malformed MCP tool result")
        if result.get("isError"):
            # A durable NFP refusal is a valid identified response for the controller.
            if value.get("schema") == "nfp.peer-result.v1":
                return value
            raise ToolRefused(
                "Peer refused the request; inspect its bound inputs and policy.",
                result=value,
            )
        return value
