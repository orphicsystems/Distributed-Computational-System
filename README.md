# NotationsOS

A local interface and orchestration layer for two independent peer systems:

- **NFP** owns financial research, paper proposals, risk policy and its journal.
- **NCP** owns engineering calculations and retained engineering evidence.
- **NotationsOS** owns the operator interface, bounded routing, request receipts
  and pause state. It cannot grant financial approval or bypass domain policy.

The first working slice includes a browser workspace, separate MCP stdio
processes, durable request IDs, saved activity, restart-safe receipts and a
persistent pause for new work. Demo inputs are synthetic. No exchange session,
trade submission, transfer, hardware actuation, cloud deployment or model API
is implemented.

## Run locally

Python 3.11+; tested with Python 3.12.13 on Windows. Use the same environment
for OS and its peer processes. The optional peers are pinned in
requirements-peers.txt; private-repository access is required.

    python -m venv .venv
    # Activate this environment using your platform's normal command.
    python -m pip install -e ".[dev]" -r requirements-peers.txt
    notations-os demo --output-dir demo
    notations-os serve --config demo/os.json --port 8765

Open http://127.0.0.1:8765. The server binds only the loopback address.
The demo command is create-only. It generates a synthetic financial snapshot and
calls NCP's existing demo-profile builder. Financial proposals become stale
after five minutes by the current policy; that refusal is expected. Historical
backtests remain available. A new demo directory creates a separate dataset and
state without overwriting earlier evidence.

The NCP adapter binds only the existing builtin statistics operation. Its
retained host resumes the same profile on restart. The engineering example is a
synthetic oscillator, not an installed or qualified physical chain.

## Operator configuration

os.json is trusted local configuration, selected at launch. It supplies
absolute executable paths with argument arrays, never shell strings. Config
files and executable selection cannot be supplied through browser requests.
Domain data, policy and host profiles are bound by the operator before serving.

NFP and NCP run in different processes and use different state directories.
NotationsOS uses SQLite only for routing receipts/pause; it is not a replacement
for NFP's journal, NCP's workbench, or the existing corpus database.

Pause prevents new state-changing requests through this OS instance. It is not
an emergency hardware stop, does not interrupt a running call, and does not
control independent clients. Calls are serialized and bounded by peer timeouts.
The UI has no approval-granting button; a paper gate can remain pending or refuse.

After a lost response, refresh activity and keep the original request ID.
Unknown outcomes are retained and never automatically resubmitted. Starting a new
request is intentional new work; the OS cannot deduplicate different IDs.
Receipts are immutable historical outcomes, not current approval attestations.

The launch command holds an exclusive configuration lock. After an abrupt crash,
inspect and stop surviving peer processes before manually removing a stale
.os-lock. Do not delete domain journals or use a second configuration to bypass
a live instance. Protect all state directories with OS access controls.

## Validation and limits

    python -m pytest -q
    python -m ruff check src tests
    python -m ruff format --check src tests

The full suite requires both pinned peers in the environment. No tests are
silently skipped when peers are absent. See docs/VALIDATION.md and
docs/ARCHITECTURE.md for evidence and remaining work.

The local browser session is protected against cross-origin requests and DNS
rebinding; it is not multi-user authentication. Any process already trusted as
the local user can access this development workspace. Peers are trusted code,
not sandboxed plugins. No production or remote deployment is claimed.

Optional browser smoke check (Playwright must be installed in the Node environment):

    node tests/browser-smoke.cjs browser-evidence

Set PLAYWRIGHT_EXECUTABLE_PATH to an installed browser when needed, and
NOTATIONS_URL to the local demo URL. The default URL is http://127.0.0.1:8765.