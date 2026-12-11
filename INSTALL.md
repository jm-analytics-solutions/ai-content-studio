# Install guide

AI Content Studio is installed by your agent, not by you. The normal flow is one sentence:

> Install this plugin: https://github.com/jm-analytics-solutions/ai-content-studio

You will only be asked for things that genuinely need you: repository access (or a trusted release ZIP), memory consent, content approval, and authorization for anything with a cost or a license implication. Never paste credentials into a chat.

## Host contract (for the agent)

Follow this contract when a user gives you the repository URL.

1. Fetch the reviewed Git revision (or the user's authorized release ZIP) into a user-owned folder. Inspect `plugin.json`, `scripts/plugin_setup.py` and `hooks/` before executing anything. Do not run remote scripts blindly.
2. Determine your own host, not just what is installed: call `python scripts/plugin_setup.py --host <pi|codex|claude> --apply` from that folder. `--apply` detects platform, CPU/RAM/disk and existing tools, validates manifests and skills, registers the plugin through your native mechanism, and runs a local encode/decode smoke test when FFmpeg is present. It preserves the user's model, accounts and settings, and never asks the user to run commands.
3. Reuse what exists: your native skills, plugins, memories, AGENTS.md/CLAUDE.md instructions and authorized MCP tools. Do not duplicate or overwrite them. Do not ask the user to create any external account, workspace or catalog — the framework works fully without them.
4. Install only the media modules a task actually needs. Research and memory work with the standard library alone. Ask before spending, installing system-wide packages, or enabling anything with a cost.
5. Report observed checks separately from untested capabilities. Ask the user to open a fresh chat after registration.

`--self-test` runs the checks without registering. `--host auto` infers the host from process context. Support diagnostics (no paths, credentials or memory data): `python tools/acs.py studio diagnostics`.

## Registration per agent

| Host | Native mechanism | Status |
|---|---|---|
| Pi | `pi install <folder>` (done by `--apply`); skills and extension via `package.json` | **Verified** on Pi 1.9.1 / Windows x64: registration, skill discovery, consent dialogs, memory continuity |
| Codex | `codex plugin marketplace add <folder>` + `codex plugin add ai-content-studio@acs-local`; review and trust hooks in `/hooks` | Prepared — manifests validated; **not validated in a real Codex client** |
| Claude Code | `claude plugin marketplace add <folder>` + `claude plugin install ai-content-studio@acs-local`; expert alternative: `claude --plugin-dir <folder>` | Prepared — **not validated in a real Claude Code client** |

The optional local MCP server (`mcp.json`, stdio, no ports) exposes a small read-oriented toolset: diagnostics, scoped recall, campaign status, procedure read, bounded creative review. Approvals are never MCP tools — production approval is a human action in a real dialog (Pi) or at an interactive terminal (fallback).

If your host's version does not recognize a command, consult that host's official docs and fall back to the skill/CLI flow instead of writing over its configuration.

## Memory, learning and consent

Off by default. In Pi, ask once when the user wants onboarding:

- **Local learning** — small scoped preferences in a private local store (`%LOCALAPPDATA%\AIContentStudio` / `~/Library/Application Support/AIContentStudio` / `$XDG_DATA_HOME/ai-content-studio`; override with an absolute `ACS_DATA_HOME`). Never full transcripts or secrets.
- **Context sharing** — separate consent; short relevant excerpts may reach your host model when the request relates. The host may retain what it received in its own session; deleting a fact here does not rewrite host history.

Review: `acs studio search brand:<slug>`, `snapshot`, `dream` (deterministic review), `undo/obsolete/delete <id>`, `export/import` (private file, outside the checkout). Brand profile: `acs studio brand set <slug> --name ... --market ...`.

## Campaign production with approval bound to content

```text
acs studio campaign draft <brand> <name> --script-file script.md --project <composition-folder>
acs studio campaign approve-script <brand> <name> --revision 1
acs studio campaign preview <brand> <name> --revision 1 --output preview.mp4
acs studio campaign approve-preview <brand> <name> --revision 1
acs studio campaign final <brand> <name> --revision 1 --output final.mp4
```

In Pi, `acs_confirm` opens a native dialog showing the exact script/preview revision; approval is recorded against a token bound to that revision's content. Elsewhere, confirmations happen at an interactive terminal. The engine blocks previews before script approval, finals before preview approval, and any render after files change. Nothing publishes. Keep compositions in a dedicated folder with outputs outside it. The legacy `av render` path is for technical/manual projects — do not use it to bypass approvals.

## Expert mode (optional)

Windows launchers remain for terminal-first use: `Instalar.cmd` (modules; `-CheckOnly`, `-UseSavedModules`, `-NoWinget`), `Configurar.cmd` (host/model/modules/language/brand), `Diagnosticar.cmd` (`doctor`, `demo --output demo.mp4`, `benchmark --gpu`, `av …`), `Iniciar.cmd`, `Actualizar.cmd`. macOS/Linux: `scripts/install.sh --check-only`. Cross-platform CLI: `python tools/acs.py --help` and `python tools/acs.py studio --help`.

## Update, uninstall and recovery

**Update:** have the agent fetch the new revision, or in a clean Git checkout run `Actualizar.cmd -Ref vX.Y.Z -Apply` (fast-forward only, re-checks modules). ZIP users: extract the new version into a new folder and register that path; remove the old registration to avoid duplicates. Back up private data first: `acs studio export <private-path>/PERSONALIZATION.json` (or the whole private folder with hosts closed).

**Uninstall:** unregister from your agent (`pi remove <folder>`; disable/uninstall in Codex/Claude). Private memory, brands and projects are **kept by default** — delete them separately if you really want them gone. Remove the plugin folder only after unregistering.

**Recovery:** install a previous trusted ZIP/checkout into a new folder; older versions do not know about newer memory data, so keep the backup and the private folder intact.

## Troubleshooting

- Hook returns no context: check consent (`studio onboarding`), the brand scope, and that the prompt is work-related.
- MCP server missing: install the optional SDK (`--install-mcp`) or disable the server in your host and use the CLI.
- FFmpeg missing: install from the official source; research/memory still work without it.
- Safe support request: attach `acs studio diagnostics` output and a reproduction with synthetic assets — never private brands, memories or credentials.

No telemetry is enabled by this project. External connectors (only if you already have them authorized) are used read-only with your explicit request; costs always need your approval.
