# AI Content Studio adapter for Codex

This adapter is optional. The framework remains agent-independent.

- Use `tools/acs.py` for runtime checks and `tools/av.py` for local audiovisual helpers.
- Resolve paths relative to the checked-out framework; do not assume a user-specific root.
- Read only the applicable `skills/studio-*` skill; native hook trust remains a user decision.
- Keep local brand profiles, campaigns and MCP credentials outside version control.
- Do not publish, schedule, alter an account, spend provider credits or replace an approved editor without explicit authorization.
