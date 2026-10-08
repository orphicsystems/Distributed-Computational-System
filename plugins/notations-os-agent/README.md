# NotationsOS agent plugin

Reviewable local plugin package; not installed or published by this change.

The operator installs the pinned Python runtime and peers once, and binds
NOTATIONS_OS_CONFIG and NOTATIONS_OS_GRANT in the MCP host's process environment.
The executable notations-os-mcp must be available to that host; hosts with an
absolute-command setting should use the installed executable's absolute path.
No default grant is embedded in this plugin. Missing configuration fails closed.

After connection, ask the LLM to inspect capabilities, backtest the bound
snapshot, review a paper proposal, or inspect engineering evidence. The skill
uses MCP tools directly and preserves request IDs during recovery.
See ../../docs/AGENT-OPERATIONS.md for setup and permission boundaries.
