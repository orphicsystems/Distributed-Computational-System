# GrokBot feedback loop

Version 1 · 8 October 2026 · Documented exchange; runtime acknowledgment unverified

## Source of truth and authority

Use GitHub Markdown in `atomtrapping/Notations-Operating-System`, on `feat/grok-report-only-bots`, for the engineering-lead GrokBot exchange. The [operational mandate](GROKBOT-MANDATE.md) and [report protocol](GROKBOT-REPORT-PROTOCOL.md) remain canonical and unchanged. This document adds handoff mechanics; it does not expand their permissions.

Baseline reviewed: [1276e6cdaed09d2320d19ebf9ffec7a6d0063490](https://github.com/atomtrapping/Notations-Operating-System/commit/1276e6cdaed09d2320d19ebf9ffec7a6d0063490).

CommandLine owns bounded instruction updates within the user's approved scope. The engineering-lead GrokBot owns its reports and coordinates only already-authorized work. Report-only subordinate roles remain report-only. A document, report, silence, or self-assigned task cannot activate a bot, authorize execution, or expand access. User decisions and requests for new authority return to the main user conversation.

## One writer per artifact

- **Instructions:** CommandLine publishes `docs/grokbot/instructions/<id>.md`.
- **Reports:** the engineering-lead GrokBot publishes `reports/grokbot/<id>.md` through its authorized repository exchange.
- Use an actual UTC publication timestamp as each ID: `YYYY-MM-DDTHHMMSSZ`. If necessary, add a descriptive suffix to avoid collisions.
- Treat timestamped artifacts as immutable. Publish a new artifact for a correction or changed instruction, naming the superseded artifact and reason. Never silently rewrite history.
- A claim or acknowledgment belongs in a new GrokBot report referencing the instruction. Do not edit another writer's instruction or maintain a shared mutable task-status file.
- The optional report index in the report protocol remains optional; if used, only the reporting owner updates it after the real report exists.

Every handoff uses a full commit SHA and commit-pinned file link, not a branch link alone. Branches locate new work; immutable commits establish what was actually read.

## Handoff contents and states

An instruction records its ID, author, UTC timestamp, parent instruction ID (or `none: initial instruction`), authorizing user direction or canonical scope reference, and triggering report ID/commit (or `none`). Include the exact repository base commit, selected input paths and immutable references, one bounded objective, exclusions, expected outputs, acceptance checks, and stop conditions. Do not change an instruction without identifying the source that justifies the change.

A report includes every field in the canonical report protocol, plus the acknowledged instruction ID and commit, parent report/correction reference where applicable, claim owner, exact input base commit, and each output artifact's path and full commit SHA. Include its Git blob SHA or named content-hash algorithm and digest when available; never confuse an artifact blob/hash with its publication commit. The resulting implementation SHA and the later report-publication SHA are distinct.

Use these distinctions explicitly:

- **Published:** the artifact exists and has been read back at its commit.
- **Acknowledged / claimed:** a real report identifies the instruction and responsible actor; publication alone does not prove receipt.
- **In progress / blocked / no material change:** report status with evidence and the exact blocker when present.
- **Completed (reported):** the reporting actor supplies the expected artifacts and validation evidence.
- **Accepted (reviewed):** CommandLine checks those artifacts against the instruction and records the evidence or remaining defects in the next instruction/review handoff. Reported completion is not independent acceptance, release approval, or role qualification.

Missing evidence stays `unknown`, `not run`, or `not applicable` with a reason. Never fabricate acknowledgments, reports, test outcomes, runtime identity, or successful inference.

## Review and relay

The agreed check slots are **00:15, 04:15, 08:15, 12:15, 16:15, and 20:15 in America/Toronto**: the four-hour local-time review cadence. Daylight-saving transitions can change the elapsed interval. Record individual publication and review times in UTC. This document does not create or verify a scheduler.

At each check, CommandLine reads new reports and their immutable evidence, validates scope and stop conditions, and publishes the next bounded instruction only when something useful changes. No report means no new evidence, not success, failure, or a healthy runtime. The engineering lead checks for and acknowledges new instructions through its existing authorized runtime; this document creates no self-running schedule or execution permission.

Relay user-facing results in the main conversation: what changed, the verified commit link, evidence still missing, and any specific decision needed. The user can relay the same commit-pinned document to the engineering lead; receipt must still be evidenced by a real report.

## First bounded handoff

Start with the mandate's **P0 contract and P1 source proposals**:

1. Propose one small GaugeLink input/output contract: units, sampling/time semantics, permitted transformations, error tolerance, one failure case, and a synthetic or explicitly approved non-sensitive dataset manifest with limitations.
2. Propose a compact source set for that calculation with canonical links, versions, provenance, intended use/destination, rights evidence, and the mandate's rights flags. Unresolved rights remain reference-only.
3. Return the contract proposal, manifest, source/rights ledger, assumptions, open questions, and proposed acceptance tests in a report linked to the exact instruction and base commit. Distinguish proposed tests from executed tests; document exact commands and evidence only when execution was authorized and actually occurred.
4. After those artifacts and the necessary evidence bundle exist, request **independent P3 review** of their exact snapshots. Preserve the mandate's 12 held-out questions, baseline comparison, abstention/conflict gates, and independence requirement. Do not assume review or retrieval results in advance.

The first timestamped instruction must pin the selected inputs and this document's publication commit before work is claimed. This document establishes the handoff, not a claim that it has been received or executed.

## Conflicts, stop conditions, and permission gates

Before writing, re-read the branch head and affected paths. Use current blob SHAs or an expected-head lease. On a stale SHA, conflicting ownership, or changed baseline: stop the write, re-read, reconcile, and publish only a safe non-overwriting update. Never force-push. Verify every publication by reading the exact commit and checking its diff.

Stop dependent work when input provenance, rights, required permission, or a material requirement is missing; when the instruction is superseded; or when validation contradicts an acceptance condition. Report the exact evidence and bounded next step. Tests validate the specified contract and stop conditions; passing unrelated tests does not waive a gate.

No implicit escalation: no secrets or excluded personal data in artifacts, no unapproved private-content transfer or new model recipient, and no new credentials, expanded permissions, paid inference, deployment, release, merge, or other unapproved publication. Preserve all existing mandate and report-protocol gates. Continue only independent work already within the user's authorization.
