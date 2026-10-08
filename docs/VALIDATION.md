# Validation evidence — 0.2 candidate

Executed locally on Windows with Python 3.12.13; NCP remains pinned at
e6af2d48bfe7511185f6ebefa8cce7380cbc5d54. No NCP source changed.

- 40 NotationsOS tests and 40 NFP tests pass (80 distinct tests).
- Reproductions initially failed for blocked pause/status/independent NCP work,
  in-flight duplicate latency, missing agent grants/contracts/recovery,
  aggregate over-allocation, cancellation and crash ownership.
- Additional red/green tests cover unbound/missing completed peer evidence,
  host-environment connection configuration, oversized MCP results and
  attributed pause actions.
- Actual MCP client subprocess exercise: OS discovery, NFP backtest, proposal,
  gate, reservation inspection/cancellation, NCP analysis, pause and restart.
  Eligible paper proposals remain pending approval.
- Lost OS acknowledgment is recovered from the actual NFP journal; the retained
  journal confirms exactly one backtest occurrence.
- Native ownership lock is released after forcibly terminating its holder.
  Create-only SQLite backup is reopened and its saved receipt compared.
- Reservation race across independent SQLite connections admits only one of
  two proposals exceeding the combined budget. Restart, expiry, clock rollback
  and a failed journal append are covered.
- Ruff lint/format and git diff whitespace checks pass.
- Both 0.2 wheels built and installed non-editably. Import paths resolve to
  site-packages. Seven runtime/MCP cases pass again using installed entry points.
  These are repetitions of existing tests, not additional unique cases.
- Plugin manifest and bundled skill pass the system validators (PyYAML 6.0.3
  used by validation tooling only). Dependency compatibility check passes.

The browser regression remains in the runtime suite. Prior 0.1 desktop/mobile
browser evidence is retained, but this increment prioritizes MCP and does not
claim a new browser redesign or production web service.

## CI scope

The checked-in core workflow uses read-only repository permissions, pinned
checkout/setup-python actions, Windows/Linux and Python 3.11/3.12 matrix entries.
It does not need private peer credentials. These jobs intentionally exclude
full private-peer integration and label that exclusion.

Full release qualification still requires the complete pytest suite with the
compatible pinned OS/NFP/NCP set. No optional missing-peer skip is used in that
suite. Local tests do not establish that remote CI ran or passed; see the PR
checks separately.

## Remaining qualification

No sustained load/soak, external security review, remote multi-user identity,
real-market feed/entitlement test, live account reconciliation, exchange execution,
economic strategy validation or physical qualification is claimed.
The CLI is an installation/host launch mechanism; MCP is the daily agent interface.


## 0.3 library-informed evaluation increment

Local Windows/Python 3.12.13: 44 full-suite tests, including the new
chronological comparison and MCP boundaries. NFP retains exact inputs and
assumptions; OS tests exercise real installed processes, retries and restart
retrieval without duplicate evaluation. Ruff formatting and lint checks pass.
This is local implementation evidence, not independent strategy validation.
Hosted runner qualification and point-in-time data remain separate release gaps.
