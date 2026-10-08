# Peer architecture

LLM/agent -> NotationsOS MCP -> independent NFP and NCP peer processes.

NFP owns financial data semantics, strategy calculations, proposals, deterministic
risk, reservation state and its audit journal. NCP owns engineering grants,
calculations and retained workbench evidence. NotationsOS owns tool grants,
routing, request identities, receipts and admission pause. The existing NCP
corpus remains the knowledge store; no replacement database or ingestion path
is introduced here.

NCP source is unchanged at e6af2d48bfe7511185f6ebefa8cce7380cbc5d54.
OS and NFP reuse its bounded stdio MCP transport library. Finance does not call
through the NCP application. NET-prefixed engineering tools remain compatibility
identifiers, not a separate current architecture.

## Admission and recovery

1. Validate the operator grant, advertised tool, exact fields and limits.
2. Match the stable request ID against frozen system/operation/arguments.
3. Check pause and capacity; persist outcome_unknown before dispatch.
4. Dispatch one background call per peer, outside the receipt database lock.
5. Store completed/refused evidence or leave uncertainty.
6. Expose retained status and bounded history. Never automatically resubmit.
7. For NFP, recover uncertain receipts only from matching journal request digests.

A crash before dispatch can leave a conservative unknown receipt even if no
domain work ran. In-flight duplicates return the retained uncertainty promptly.
A different ID denotes intentional new work; no semantic exactly-once guarantee
exists across different IDs or independently configured hosts.

Native OS locks scope a launcher to one resolved database and release on process
termination. SQLite FULL synchronous writes and integrity checks protect local
state within the platform's durability guarantees. They do not provide
distributed consensus, cryptographic signing or hostile-administrator protection.

NFP's separate reservation SQLite database uses BEGIN IMMEDIATE and decimal
arithmetic for aggregate pending notional. Reservation is committed before the
proposal journal: journal failure leaves a conservative reservation, not free
budget. Cancellation/expiry releases pending budget; gate checks active
reservation plus data/policy/approval. Reservations are not balances or fills.

## Trust and usability

Each connection has one trusted operator-bound principal, system set and tool
allowlist. Grants cannot be changed through tools. File permissions and host
sandboxing must prevent an agent editing its own bindings. Per-project tenancy,
remote OAuth, approval identity federation and signed audit retention are
separate missing boundaries.

The MCP host launches the entry point. The user asks for research in natural
language and receives structured evidence through their agent. The browser
remains an optional local development demonstration; no production HTTP or
multi-user service is claimed.

Sources: [MCP transport specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)
and [MCP tools specification](https://modelcontextprotocol.io/specification/2025-11-25/server/tools).
