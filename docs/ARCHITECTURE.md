# Peer control architecture

NotationsOS -> NFP: financial research and paper decisions.
NotationsOS -> NCP: engineering evidence and bounded calculations.

The OS repository was confirmed empty (no remote branches) before implementation.
NFP's existing draft slice was preserved and extended in its own repository.
NCP source is unchanged; its inspected e6af2d48bfe7511185f6ebefa8cce7380cbc5d54
library and host supply the engineering execution path.

## Ownership

| Responsibility | Owner |
| --- | --- |
| Browser interface, fixed routes, request identity, pause and routing receipt | NotationsOS |
| Dataset semantics, strategy calculations, proposals, financial policy, financial journal | NFP |
| Engineering grants, calculation registry, replay and retained workbench | NCP |
| Shared corpus filing and retrieval governance | Existing NCP database; not duplicated here |

Library reuse does not require a live NCP application for financial work.
NFP independently imports the existing ciw MCP transport. OS implements a client
for that bounded stdio profile, not another JSON-RPC server. Both peer processes
are started from explicit local operator bindings, with shell=False.

There is no universal execution endpoint. OS maps fixed system/operation pairs
to operator-allowed tools and checks exact argument shapes. A peer's tool hints
do not expand the OS allowlist. NCP retains its NET tool names for compatibility.

## Request lifecycle

1. Validate target, operation, fields and request ID.
2. Match an existing ID against the exact request hash; return its saved receipt
   or refuse changed input.
3. Check pause and budgets. Commit an outcome_unknown receipt BEFORE dispatch.
4. Send one bounded request to the selected peer. No automatic retries.
5. Persist completed/refused evidence or retain outcome_unknown after an
   ambiguous interruption.

NFP state-changing requests use nfp_run and are also retained by NFP.
NCP analysis uses net_execute. NCP attempt IDs are "os-" plus the full SHA256 of
the OS request ID, preserving deterministic correlation while meeting NCP's
identifier syntax. The OS receipt records peer_attempt. The Windows adapter uses
extended-length paths to retain full identities under nested workspaces.

SQLite serializes receipts; an in-process lock serializes dispatch. The supplied
launcher allows one host per configuration. This is not distributed consensus
or cross-host exactly-once execution. Peer request IDs and retained unknown
outcomes prevent silent retries, not all possible duplicate user intentions.

A peer timeout kills that peer process, marks the outcome unknown and leaves
the other peer usable. Restart is explicit. Existing successful receipts and
pause survive restart. NCP reopens its own retained host; old OS receipts are
read without executing either peer. Reconstruction of OS receipts from domain
journals is future work, not an automatic reconciliation claim.

## Interface boundaries

The HTTP development server binds 127.0.0.1 only. It checks exact Host, Origin
and Sec-Fetch-Site, and requires a random same-origin CSRF token for POST.
Only fixed static assets are served; no file browsing, network destinations,
commands, paths, policies or approval authority can be supplied by browser tools.
Results render through textContent. CSP forbids external scripts, framing and
external connections.

This is a local user's workspace, not authenticated multi-user or remote control.
Identity federation, operator grants and revocation remain future work. A
matching paper gate result does not trigger fills or orders. NFP's single-buy
notional policy is not aggregate portfolio protection.

Budgets: 64 KiB configuration/request bodies; 1 MiB MCP messages and retained
results; 5,000 OS receipts per database; 50 recent receipts in the UI; ten-second
peer response deadline. Historical records remain in SQLite. NCP's existing
execution/artifact budgets and NFP's journal budget additionally apply.
A pause can wait for the current serialized call/timeout; it is not an emergency
stop and makes no hardware safety claim.

## Next bounded increments

1. Authenticated OS principals, scoped operator decisions and revocation checked
   locally by NFP; no self-approval through an LLM tool.
2. NFP portfolio ledger, reservations and aggregate exposure before paper fills.
3. Read-only point-in-time data adapters with verified venue mapping/entitlements.
4. A financial investigation graph with corrections and stale descendants, reusing
   compatible NCP primitives inside NFP's own boundary.
5. Explicit reconciliation of unknown OS receipts against retained peer evidence,
   without automatically rerunning work.
6. Reconcile the existing corpus-retrieval development branch and dependency gate
   before connecting curated evidence; no new corpus or blanket ingestion.

Live money movement and hardware actuation remain separate, unauthorized stages.
