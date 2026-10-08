# Operator runbook

## Before connecting

Verify package pins and complete the full suite in the target environment.
Protect profiles, grants, domain inputs, journals and executables with OS access
controls. Do not give the research agent unrestricted shell/file-write access
to those same locations. Peers are trusted code, not sandboxes.

One OS process owns the resolved database. Native ownership locks survive as
small files but release automatically when the process exits. Do not delete a
live owner-lock: its presence alone does not mean the state is locked. Both
launchers use the same database-scoped lock, even with different config paths.
Use local disks; network filesystem locking is not qualified.

## During use

Start with os_capabilities, os_status and domain capabilities. Use stable IDs,
inspect results and distinguish synthetic/historical/current evidence.
Keep pending paper reservations within NFP's aggregate policy.
Pause admission before maintenance. Accepted jobs may finish after pause.

No process auto-restarts a failed peer, retries unknown work or grants approval.
The ten-second peer response deadline disconnects an unresponsive peer; the
other peer remains usable after startup. Both peers must start successfully
when included in the profile; degraded initial boot is not implemented.

Budgets: 64 KiB config/grant/tool input, 1 MiB incoming peer message and retained
receipt, 5,000 OS receipts, 50 history entries per page, 10,000 reservation
records, 16 MiB NFP journal, 4,096 requests per inherited MCP connection.
Plan explicit archival/reconnection before limits; never delete history to
make a risk gate pass.

## Uncertain outcome

Keep the original request ID. Inspect os_run_status. When no longer in flight,
os_reconcile can read retained NFP evidence without submitting a new request.
It accepts only the expected peer, request ID, request digest and valid status.
Missing evidence remains unknown. NCP recovery and legacy 0.1 receipts require
manual review of the retained domain workbench; do not use a new ID to retry.

## Backup and recovery

The maintenance helper notations_os.state.backup(controller, new_destination)
uses SQLite's online backup API, checks integrity, and refuses existing paths.
It backs up OS receipts/pause only. A backup is not a complete system restore.

For a consistent full backup, disconnect the agent host, confirm accepted work
has settled and peer processes have stopped, then retain the complete OS
database, NFP journal AND its .reservations.sqlite sibling, NCP workbench, bound
inputs, config, grant and package pins under equally restricted access.
Never restore only the reservation database or only the journal.
Retain failed/partial backups for inspection; no auto-overwrite or cleanup.

Restore into a NEW isolated directory/profile, validate database/journal
integrity and replay/status comparisons, and inspect unknown work before
resuming. A restored historical receipt is not current risk approval.
Backups are not encrypted/signed by this software. Off-device recovery,
retention, RPO/RTO and disaster exercises require operator qualification.

## Upgrade from 0.1

Stop the old host and preserve its evidence. New policy hashes include the
aggregate reservation limit; old proposals may no longer match. There is no
silent rewrite or acceptance of old proposals. Legacy proposals without an
active reservation cannot pass the new gate. A new peer response includes
request_sha256; an old peer cannot satisfy the 0.2 completion contract.
Use the pinned compatible OS/NFP pair. NCP stays at the inspected pinned commit.

The JSONL append lock still fails closed after an interrupted append. Inspect
the journal and prove no writer remains before repairing that lock manually;
the OS ownership-lock improvement does not imply journal auto-repair.

MCP output data is capped at 384 KiB to leave room for text/structured-content
framing. Larger evidence remains retained locally and returns an explicit
operator-export requirement; it is never silently truncated or re-executed.
Pause/resume changes retain the bound principal in control_events; the control
audit has a 10,000-event budget. Rejected transport calls are not a full security
access log; centralized security logging remains a qualification gap.
