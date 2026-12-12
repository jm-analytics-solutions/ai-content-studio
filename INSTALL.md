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

**Before updating:** close active jobs, back up the entire private data folder and keep your projects and shared assets. A notes export alone does **not** back up assets or approvals. Preserve local changes before updating any managed checkout.

- **Pi Git package:** inspect `pi list`. If this repository appears as `git:github.com/jm-analytics-solutions/ai-content-studio@...`, a tag or commit is pinned. After reviewing the new version, select it explicitly with `pi install git:github.com/jm-analytics-solutions/ai-content-studio@v0.4.0-alpha.2`. Reopen Pi, check `pi list` and use `/acs-status`. Do not add a Git package alongside a local-folder installation. `pi update` alone updates the host, not this pinned plugin.
- **Clean Git folder:** fetch the reviewed tag (`git fetch origin tag v0.4.0-alpha.2`), then `git merge --ff-only v0.4.0-alpha.2` in the registered folder. If it cannot fast-forward, stop and inspect differences. On Windows `Actualizar.cmd -Ref v0.4.0-alpha.2 -Apply` also rechecks saved media modules and may install missing dependencies; use only with permission.
- **ZIP:** unpack in a separate folder, verify it, then replace the old registration. Don't overwrite a folder with local changes.
- **Verify:** from the updated folder run `python scripts/plugin_setup.py --host terminal --self-test` without registration. Reopen the host after updating.

## Choosing optional tools

Ask in your own words, or use `python tools/acs.py studio tools --goal expressive-voice`. Other goals: `narration`, `character-voice`, `audio-mix`, `subtitles`, `photos`, `video`. The report checks local discovery, gives official sources and proposes a test. It does not install, download, change a voice or prove compatibility. A missing result may mean the tool is in another environment. Check that first.

For [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), CustomVoice can test different delivery styles; VoiceDesign is for a new original voice. The selected Python is checked for `qwen_tts`; `paths.qwen_model` can point to an existing local checkpoint directory in ignored configuration. Use a separate compatible environment if needed. No bundled Qwen installer or generation backend. Review the exact model license, hardware, available memory and download size before deciding.

**Uninstall:** unregister from your agent (`pi remove <folder>`; disable/uninstall in Codex/Claude). Private memory, brands and projects are **kept by default** — delete them separately if you really want them gone. Remove the plugin folder only after unregistering.

**Recovery:** install a previous trusted ZIP/checkout into a new folder; older versions do not know about newer memory data, so keep the backup and the private folder intact.

## Troubleshooting

- Hook returns no context: check consent (`studio onboarding`), the brand scope, and that the prompt is work-related.
- MCP server missing: install the optional SDK (`--install-mcp`) or disable the server in your host and use the CLI.
- FFmpeg missing: install from the official source; research/memory still work without it.
- Safe support request: attach `acs studio diagnostics` output and a reproduction with synthetic assets — never private brands, memories or credentials.

No telemetry is enabled by this project. External connectors (only if you already have them authorized) are used read-only with your explicit request; costs always need your approval.
