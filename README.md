# NotationsOS

NotationsOS is the **MCP interface for an LLM or agent** to control two independent
systems: NFP for financial paper research and NCP for engineering evidence.
Daily use is conversational. Installation and maintenance are operator tasks.

```mermaid
flowchart TD
    Agent[LLM or agent] --> OS[NotationsOS MCP interface and orchestration]
    OS --> NFP[NFP financial research and paper proposals]
    OS --> NCP[NCP engineering and control]
```

The 0.3 candidate adds cost-aware chronological financial evaluation alongside explicit agent grants, strict input/output tool contracts,
background domain work, retained request identities, paginated evidence,
matched NFP recovery, and persistent paper reservations. A slow NFP call cannot
block MCP pause/status or independent NCP work. No tool grants approval, submits
orders, moves funds, deploys or actuates hardware.

## Connect your agent

The operator installs the Python package and pinned peers, then selects:
- an existing os.json profile containing absolute peer executable bindings;
- a grant file, such as examples/research-grant.json, reduced to the needed tools;
- the installed notations-os-mcp executable as the host's stdio MCP command.

Supply absolute profile/grant paths using NOTATIONS_OS_CONFIG and
NOTATIONS_OS_GRANT in the MCP host environment, or --config and --grant launch
arguments. These are host settings, not commands the user types during research.
The reviewable Codex plugin is plugins/notations-os-agent. Nothing auto-installs.

Ask your agent: "Inspect our research capabilities, backtest the bound market
snapshot, and explain its provenance and limitations." The workflow is discover,
submit, inspect status, review evidence. See [agent operations](docs/AGENT-OPERATIONS.md).

The grant is an operator-controlled local file, not remote user authentication.
No wildcard grants, policy changes, arbitrary file paths, shell commands or
approval tokens are accepted as tool arguments. Restrict the host's file/shell
permissions separately; a same-user agent with unrestricted filesystem access
can change operator files. Tools expose evidence only from granted systems.
The grant does not isolate individual projects/accounts within a system.

## Operator installation and maintenance

Python 3.11+; Windows Python 3.12.13 is locally tested. Private peer repository
access is required. Do not embed Git tokens in configurations.

    python -m pip install -e ".[dev]" -r requirements-peers.txt
    notations-os demo --output-dir demo

The create-only demo is synthetic and becomes stale for proposals after five
minutes. A backtest can still use historical data. Bind reviewed data for actual
research; no automatic quote refresh is implemented.

Optional browser demonstration:

    notations-os serve --config demo/os.json --port 8765

The browser is a development/oversight surface with local origin checks, not
authenticated remote service infrastructure. Use MCP for the primary workflow.
The MCP and browser launchers cannot share a live database simultaneously.
Both use an OS-managed database ownership lock that is released after a crash.

## Evidence and readiness

    python -m pytest -q
    python -m ruff check src tests
    python -m ruff format --check src tests

The full suite requires the pinned NFP/NCP peers; absent dependencies fail rather
than silently skipping full qualification. CI separately labels core unit checks.
Read [validation](docs/VALIDATION.md), [architecture](docs/ARCHITECTURE.md) and
[operations/recovery](docs/OPERATIONS.md).

This is a hardened local paper/research candidate, not a qualified production
trading system. Market providers/entitlements, actual portfolio reconciliation,
external approval identity, signed audit retention, remote authentication,
sustained load tests and independent security review remain release gates.
