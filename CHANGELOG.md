# Changelog

All notable changes to AI Content Studio. This project follows [semantic versioning](https://semver.org/) as far as an alpha allows. Dates are ISO.

## [0.2.0-alpha] — 2026-12-11

First public pre-release. Adds an agent-plugin layer on top of the v0.1 engine.

### Added
- Universal plugin package: portable `plugin.json` (Agent Plugins 1.0.0 schema), Pi `package.json` extension, Codex overlay + hooks, Claude Code manifest + hooks, local stdio MCP server (optional SDK).
- Private local memory (SQLite + FTS5 with LIKE fallback): scoped facts with provenance, opt-in learning and separate opt-in context sharing, corrections/undo/obsolete/delete with anti-resurrection tombstones, export/import, deterministic review (`dream`) with a reversible archive.
- Evidence-bounded adaptation: creative-review packets and versioned private recipes, withheld or purged when their source evidence changes or is deleted.
- Campaign engine with human approval bound to exact revisions (script → preview → final), composition digests, render budget, tool-outcome tracking.
- Research handoff validation and per-brand/market caching with canonical URLs.
- Host-guided setup (`plugin_setup.py --apply/--self-test`) with native registration, hardware detection and a local encode/decode smoke test.
- Acceptance suites: scripted seven-turn conversation through the real Pi client (loopback model, no paid calls) and a synthetic media rehearsal (selection, collage, voice, transcription, corrected re-render).
- Brand-profile CLI, flexible brand-folder recommendation, optional-connector contracts (external platforms never required).

### Verified
- Pi 1.9.1 on Windows x64: registration (idempotent), skill discovery, native consent dialogs, cross-session and cross-client memory recall, media pipeline end-to-end.
- 21 unit tests; manifests validated against official Agent Plugins schemas; zero third-party binaries, models or credentials distributed.

### Limitations
- Codex and Claude Code: manifests and hook payloads validated offline; **not validated in their real clients**.
- macOS/Linux: stdlib core portable, full installation **not validated**.
- Scripted-response tests validate plumbing, not a live model's creative judgment.
- An approved-video correction re-renders the full clip; no partial re-render.
- Automatic learning covers a fixed set of creative topics (logo size/position, tone, captions, pace, transitions, response format); broader procedure capture is manual with human review.
- Windows whisper.cpp auto-install is x64-only; GPU encoding off by default (CPU fallback); no driver updates.
- License: Apache-2.0 for project code; third-party components keep their own licenses (see THIRD_PARTY_NOTICES.md).

## [0.1.0-alpha] — 2026-12-11

Initial alpha (previously "AV-Framework" working name).

- Agent-independent CLI (`acs.py`) with hardware diagnostics, benchmark and performance profiles; audiovisual CLI (`av.py`): inspect/select/collage/frames/quality/duplicates, Kokoro TTS, whisper.cpp transcription, subtitles, mix, cover, HyperFrames render with CPU fallback, validation.
- Windows first-class installers with WinGap-free offline mode, idempotent reuse of existing runtimes; whisper.cpp/Kokoro assets downloaded from official sources with SHA-256 verification.
- Synthetic demo: fully procedural MP4 (no third-party media) proving encode/decode locally.
- Optional provider contracts: Notion (read-only) and vidIQ (approval-gated, no publishing) — both optional; the framework never required them.
- Verified on a clean-folder Windows x64 install; 8 unit tests.
