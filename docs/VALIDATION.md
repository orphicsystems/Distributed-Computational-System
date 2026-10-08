# Validation evidence

Executed locally on Windows, Python 3.12.13, with NCP installed from pinned
e6af2d48bfe7511185f6ebefa8cce7380cbc5d54 and the companion NFP peer changes.

- Initial OS and NFP peer tests failed at collection before implementation.
- 19 OS tests passed, including actual NFP and NCP subprocesses, engineering
  execution, paper proposal/gate, peer isolation, restart, persisted pause,
  concurrent duplicate requests, crash-before-response and changed-ID conflicts.
- 36 NFP tests passed, preserving the original 32 checks plus four peer cases.
- Ruff check and format check passed across both repositories.
- Installed dependency compatibility check passed.
- Browser flows passed with headless Microsoft Edge at 1440x1100 and 390x844:
  backtest, engineering analysis, paper proposal, gate, pause, reload and resume.
  No page errors, external requests or horizontal overflow were observed.
- Browser-generated UUIDs exposed NCP's letter-first identifier constraint.
  A failing real-process regression test preceded the stable attempt-ID mapping.
  That test then exposed Windows legacy path limits; extended-length paths in
  the OS adapter fixed retention without changing NCP.
- A stale synthetic snapshot was rejected by NFP during browser testing, while
  the backtest still completed. Tests with fresh synthetic fixtures confirm
  eligible proposals remain pending approval.

These are local development results, not remote CI, market validation, physical
qualification or performance evidence. The full NCP suite was not rerun because
no NCP source was changed. Only the exercised pinned host/instrument path is
claimed. The UI is a local demonstration, not a deployed OS release.

Reproduce Python checks with the README commands. Browser test source is
tests/browser-smoke.cjs; it requires Playwright and an installed Chromium/Edge
binary, and a running synthetic demo. Browser output paths are caller-selected.
The smoke test intentionally creates research records in that demo only.

Packaging verification: built the OS wheel with all three static assets,
installed it non-editably into the peer test environment, confirmed imports from
site-packages, and reran the five runtime/HTTP tests successfully. These are
repeat validations of existing cases, not five additional unique tests.