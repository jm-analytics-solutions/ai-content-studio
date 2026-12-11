# AI Content Studio

[![CI](https://github.com/jm-analytics-solutions/ai-content-studio/actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-0.2.0--alpha-orange)](CHANGELOG.md)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

An open-source, adaptive AI plugin for marketing, creative research, brand management and audiovisual production. Local-first, multi-agent and resource-efficient.

You keep your AI agent and your model. The plugin adds a marketing/creative studio to it: commercial research with sources, brand memory that survives between chats, and local audiovisual production that waits for your approval. [Versión en español](README.es.md)

![Synthetic demo frame — procedural FFmpeg output, no third-party media](docs/assets/demo-frame.png)

## What it solves

- **You repeat yourself in every chat.** The plugin keeps scoped, private brand memories (tone, preferences, corrections) and recalls only what is relevant — with your consent, never silently.
- **Research without evidence.** Marketing suggestions come with dated, linked sources and explicit limitations; hypotheses are labeled, not passed off as facts.
- **Runaway production.** Nothing renders before you approve the exact script revision; nothing is final before you approve the preview you watched. Publishing stays yours.
- **Tool sprawl.** One CLI (Python standard library) plus your existing FFmpeg/Node runtimes. No Docker, no web services, no vector databases, no mandatory cloud accounts.

**Unpublished 0.3.0-alpha candidate:** [workspace guide](docs/workspaces.md) and [validation report](docs/candidate-0.3.md). Ask Studio to use an existing project folder and return just the current preview or approved delivery.

## What it can do

- Research commercial dates, comparable products and content opportunities for a market, and cache findings per brand.
- Plan campaigns, scripts and compositions; select the best photos/clips automatically (sharpness, exposure, duplicates).
- Produce vertical video locally (HyperFrames → MP4 H.264/AAC), voice (Kokoro) and subtitles (Whisper), plus collages and covers.
- Learn your creative preferences per brand, with review, correction and deletion at any time.
- Work inside Agent Pi (verified), with adapters prepared for OpenAI Codex and Claude Code.

## Install

Tell your agent:

> Install this plugin: https://github.com/jm-analytics-solutions/ai-content-studio

That is the whole user-facing flow. The agent fetches the reviewed copy, detects its own host and your tools, registers the plugin natively and runs a local smoke test. Your existing agent, model and accounts are reused; you are only asked for real authorizations (repository access, memory consent, content approval, anything with a cost). Details and an expert terminal mode: [INSTALL.md](INSTALL.md).

Then start a chat:

> I have a personalized-gifts business and I want help creating content.

From that conversation the framework builds context progressively — no lengthy configuration first.

### Things you can say

- «¿Qué fechas comerciales se acercan?» — research with cited sources.
- «Ayúdame a crear un vídeo para promocionar estos productos.» — a proposal first; rendering waits for your approval.
- «Tengo estas fotografías: selecciona las mejores y prepara el guion.»
- «Me gusta el guion. Crea el vídeo.» — in Pi, a native dialog records your approval of that exact revision.
- «El logo está demasiado grande y prefiero transiciones más suaves.» — a correction, learned for that brand; one-off remarks are not turned into rules.

## How it learns and how it protects you

Two separate opt-ins, both off by default: **local learning** (small, scoped facts in a private SQLite store — never full chats, never secrets) and **context sharing** (short relevant excerpts may reach your host model when you ask for them). You can pause, correct, export or delete any memory; deleted facts are blocked from coming back. Memories are data: your current request always wins. See [SECURITY.md](SECURITY.md).

## Requirements

| Resource | Minimum | Recommended |
|---|---|---|
| RAM | 16 GB | 32 GB (64 GB for advanced work) |
| CPU | 4 cores / 8 threads | 8 cores |
| Disk | SSD, 30 GB free | 100 GB |
| GPU | Optional | 6 GB VRAM+ |
| Internet | Install & downloads | Not needed for local work |

Windows x64 is the verified pilot platform. Agents: **Pi 1.9.1 verified**; **Codex and Claude Code adapters prepared but not validated in their real clients**; macOS/Linux installers prepared, not validated. Nothing here claims otherwise — see [compatibility](#compatibility-status).

## Compatibility status

- **Verified:** Pi 1.9.1 on Windows x64 — registration, skill discovery, native consent dialogs, cross-session memory, media pipeline, seven-turn conversation rehearsal.
- **Prepared, pending validation:** Codex and Claude Code (official manifests + hooks validated offline), macOS and Linux (stdlib core runs; full install untested).
- **Not supported:** anything we have not run. Tests that use scripted responses validate plumbing, not the creative judgment of a live model.

No external service is required. Notion, Google Drive, vidIQ or any other platform are optional, host-owned connectors used only as read-only evidence when you already have an authorized connection and explicitly ask for it.

## Update & uninstall

Update: point your agent at the new release (or `Actualizar.cmd -Ref vX.Y.Z -Apply` in a clean Git checkout). Uninstall: unregister from your agent; private memory, brands and projects are kept by default and can be removed separately. Full guide: [INSTALL.md](INSTALL.md#update-uninstall-and-recovery).

## Limitations (v0.2.0-alpha)

This is a pre-release. Known limits: Codex/Claude Code unverified in real clients; macOS/Linux unverified; an approved-video correction re-renders the full clip (no partial re-render); learning covers a fixed set of creative topics; the Windows transcription installer is x64-only; no GPU encoding by default (CPU fallback). Details: [CHANGELOG.md](CHANGELOG.md).

## Documentation

[Install guide](INSTALL.md) · [Architecture](docs/architecture.md) · [Design references](docs/references.md) · [Security](SECURITY.md) · [Contributing](CONTRIBUTING.md) · [Third-party notices](THIRD_PARTY_NOTICES.md) · [Changelog](CHANGELOG.md) · [License](LICENSE)

## License

Apache-2.0 — see [LICENSE](LICENSE). Third-party components keep their own licenses; nothing proprietary is presented as open source. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
