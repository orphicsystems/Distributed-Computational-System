"""Offline contract checks. No credentials or external requests are used."""

import contextlib
import io
import json
from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest.mock import patch

from notations_os.control import Controller
from notations_os.mcp import AgentHost

ROOT = Path(__file__).resolve().parents[1]


class Peer:
    def __init__(self):
        self.calls = []

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        return {"status": "completed", "artifacts": ["sanitized"]}


class BotConfigurationTests(unittest.TestCase):
    def test_grant_catalog_and_denials(self):
        grant = json.loads((ROOT / "examples/bots/report-only-grant.json").read_text())
        with tempfile.TemporaryDirectory() as temp:
            peers = {"ncp": Peer(), "nfp": Peer()}
            controller = Controller(peers, Path(temp) / "state.db")
            try:
                host = AgentHost(controller, grant)
                self.assertEqual(host.systems, {"ncp"})
                self.assertEqual(
                    {d["name"] for d in host.descriptions()},
                    {
                        "os_capabilities",
                        "os_status",
                        "os_run_status",
                        "os_ncp_capabilities",
                        "os_ncp_inspect",
                    },
                )
                for name in (
                    "os_nfp_capabilities",
                    "os_nfp_propose",
                    "os_nfp_gate",
                    "os_nfp_cancel",
                    "os_ncp_analyze",
                    "os_pause",
                    "os_reconcile",
                    "os_runs",
                    "shell",
                    "publish",
                ):
                    self.assertEqual(host.call(name, {})["status"], "refused")
                self.assertFalse(peers["ncp"].calls)
                self.assertFalse(peers["nfp"].calls)
                self.assertEqual(
                    host.call("os_status", {})["data"]["systems"][0]["id"], "ncp"
                )
                result = host.call(
                    "os_ncp_inspect",
                    {"artifact": "sanitized", "request_id": "review-1"},
                )
                self.assertIn(result["status"], {"ok", "accepted"})
                controller.close()
                controller = None
                self.assertEqual(
                    peers["ncp"].calls, [("net_inspect", {"artifact": "sanitized"})]
                )
                self.assertFalse(peers["nfp"].calls)
            finally:
                if controller is not None:
                    controller.close()

    def test_workflow_has_no_automatic_trigger_checkout_or_token(self):
        workflow = (ROOT / ".github/workflows/grok-access-check.yml").read_text()
        self.assertIn("on:\n  workflow_dispatch:\npermissions: {}", workflow)
        self.assertIn("github.event.repository.default_branch", workflow)
        self.assertIn("${{ secrets.XAI_API_KEY }}", workflow)
        for forbidden in (
            "uses:",
            "pull_request",
            "schedule:",
            "--always-approve",
            "GITHUB_TOKEN",
        ):
            self.assertNotIn(forbidden, workflow)

    def run_probe(self, payload=None, error=None, key="fake-test-value", status=200):
        workflow = (ROOT / ".github/workflows/grok-access-check.yml").read_text()
        script = textwrap.dedent(workflow.split("        run: |\n", 1)[1])
        requests = []

        class Response:
            def __init__(self):
                self.status = status

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self, size):
                self_size = 1048577
                if size != self_size:
                    raise AssertionError("Missing response bound")
                return payload

        class Opener:
            def open(self, request, timeout):
                requests.append((request.full_url, request.get_method(), timeout))
                if error:
                    raise error
                return Response()

        output = io.StringIO()
        namespace = {}
        with (
            patch.dict("os.environ", {"XAI_API_KEY": key}, clear=True),
            patch("urllib.request.build_opener", return_value=Opener()) as builder,
            contextlib.redirect_stdout(output),
        ):
            try:
                exec(compile(script, "workflow-inline", "exec"), namespace)
                failure = None
            except SystemExit as exc:
                failure = str(exc)
        if key:
            handlers = builder.call_args.args
            self.assertEqual(handlers[0].proxies, {})
            self.assertIsNone(
                handlers[1].redirect_request(
                    None, None, 302, None, None, "https://evil.invalid"
                )
            )
        self.assertNotIn(key or "NEVER_PRESENT", output.getvalue())
        return requests, output.getvalue(), failure

    def test_catalog_success_is_not_inference_claim(self):
        requests, output, failure = self.run_probe(
            b'{"object":"list","data":[{"id":"model"}]}'
        )
        self.assertIsNone(failure)
        self.assertEqual(requests, [("https://api.x.ai/v1/models", "GET", 20)])
        self.assertIn("GrokBot inference remains unverified", output)
        self.assertNotIn('"id"', output)

    def test_probe_fails_closed_without_retries_or_error_leaks(self):
        cases = [
            {"key": ""},
            {"error": RuntimeError("fake-test-value secret response")},
            {"payload": b"not json"},
            {"payload": b'{"object":"list","data":[]}'},
            {"payload": b'{"object":"list","data":[{}]}'},
            {"payload": b"x" * 1048577},
            {"status": 403},
        ]
        for case in cases:
            with self.subTest(case=list(case)):
                requests, output, failure = self.run_probe(**case)
                self.assertLessEqual(len(requests), 1)
                self.assertEqual(output, "")
                self.assertIn("Access not verified", failure)
                self.assertNotIn("fake-test-value", failure)


if __name__ == "__main__":
    unittest.main()
