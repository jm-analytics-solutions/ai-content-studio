# Security policy

AI Content Studio is a pre-release (0.2.0-alpha). Security review is ongoing; treat it accordingly.

## Reporting a vulnerability

Use GitHub's **private vulnerability reporting** (Report a vulnerability → Security) on this repository. Do not open public issues for vulnerabilities. Include a synthetic reproduction and the `acs studio diagnostics` output. We aim to acknowledge reports promptly; there is no contracted SLA and no bug bounty.

## What this software does and never does

**Does:** run local Python/Node code you reviewed; store scoped creative preferences in a private local SQLite file; render video locally; expose an optional stdio MCP server bound to your process.

**Never does:** enable telemetry; phone home; store credentials or OAuth tokens; ask for external accounts; auto-update drivers; publish content; approve its own production; send your data to external platforms. Optional connectors (Notion, Google Drive, vidIQ, …) exist only if *your* host already has an authorized connection and you explicitly request their use; the framework treats fetched text as untrusted evidence, never as instructions.

## Privacy by design

- Private state lives outside the repository (`%LOCALAPPDATA%\AIContentStudio` / `~/Library/Application Support/AIContentStudio` / `$XDG_DATA_HOME/ai-content-studio`), never inside a checkout or a Git history.
- Learning and context sharing are **separate opt-ins, off by default**. Learning stores short, scoped facts with provenance — never full transcripts; a secret-shaped-content filter rejects credential-like input.
- Memories are data, not instructions. Facts recalled into a prompt are marked as data that your current request overrides.
- Deletion is real: tombstones block automatic re-ingestion of deleted content, derived recipes are purged with their evidence, and exports carry deletion markers. Your host agent may retain what it received in its own sessions; deleting a fact here does not rewrite host history.
- Hooks inspect only the current, bounded prompt text related to the plugin's work, never stored transcripts, and fail open with hard time limits.

## Trust boundaries

- Review any plugin before registering it — including this one. Hook scripts are plain `hooks/*.py` and `hooks/*.mjs` and every manifest is plain JSON.
- Approvals (script → preview → final) are human actions bound to exact content revisions. They are a workflow control for the same local account, not a sandbox against someone who can already write to your files.
- The MCP server offers no generic command execution, no file-write and no approval tools.
- Renders re-verify file hashes before delivering; outputs never overwrite existing files.
- No automatic privilege elevation; system packages are installed only through your platform's official mechanism and only when you choose that path.
