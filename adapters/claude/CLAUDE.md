# AI Content Studio adapter for Claude Code

Optional adapter; no provider/model choice is required by the framework.

- Run the shared `tools/acs.py` CLI from the detected framework root.
- Apply relevant generic skills in `skills/studio-*`; never change the user's CLAUDE.md.
- Use environment variables or ignored local configuration for machine-specific paths.
- Keep real brand data, material, secrets and account identifiers local/private.
- Ask before paid generations, account modifications, scheduling or publication; default to no external writes.
