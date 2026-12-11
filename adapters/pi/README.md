# Pi adapter (optional)

AI Content Studio is a normal directory/CLI; Pi is not required. Point Pi at the framework root only for a task that needs its tools.

- Run `python tools/acs.py doctor` from the framework root.
- Load the applicable `skills/studio-*` skill; use `acs studio` for private state and workflow.
- Keep brand skills/profiles in private local storage; never copy them into the distributable framework.
- Keep MCP credentials in Pi's own user configuration. Provider calls follow `providers/*/provider.json` policy.
- Do not modify global agent configuration or install skills globally from this adapter.
