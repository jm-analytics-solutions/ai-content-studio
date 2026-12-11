---
name: studio-runtime
description: Install, update or diagnose the AI Content Studio plugin from a reviewed URL or ZIP; choose host, reuse dependencies and preserve private state.
---

# Generic portable runtime

## Principles

- Inspect the existing installation before proposing or executing installation.
- Resolve framework paths from its root; use env vars or ignored local config for machine-specific overrides.
- Keep secrets out of configuration, logs and Git.
- Hardware acceleration is opt-in only after a real probe; CPU remains the fallback.
- Optional providers and runtimes may be missing without blocking unrelated work. Never require any external platform or knowledge-management service; never ask the user to create accounts, workspaces or catalogs for this framework.

## Procedure
1. Read `../../INSTALL.md`. Given a repository URL, fetch the reviewed Git revision or authorized ZIP into a user-owned folder; inspect the manifests, setup and hooks before execution. Use `scripts/plugin_setup.py --host <current-host> --apply` yourself. Detect and reuse the toolchain; pick the smallest missing media module only if the task needs it. Never send the user to a terminal unless the host cannot proceed or needs real authorization. Preserve its model, accounts and settings. For support use `python tools/acs.py studio diagnostics` (no paths, credentials or profile data).
2. Before installing anything, check what the host already provides — native skills, plugins, memories, AGENTS.md/CLAUDE.md instructions, authorized MCP tools — and reuse them where they already cover the need; do not duplicate or overwrite host configuration.
3. The private memory location is chosen automatically per platform; do not ask the user to pick a storage technology. If the user already has an organized brand/project structure, work against it and reference originals; create folders only for authorized work.
4. Select `balanced` by default, `low_resource` for constrained memory or concurrent apps, and `gpu_experimental` only after a successful hardware/encoder check.
5. Reuse an existing compatible runtime. Install only when the user has asked or selected the explicit installer option.
6. Install dependencies into a project-local environment; lock exact direct/transitive versions for repeatability. Do not silently update a working runtime.
7. Test a clean copy in a different path with no brand folder, local config or credentials.
8. Report observed checks separately from untested capabilities. Ask the user to open a fresh chat after registration. In Pi ask for the two memory choices through `acs_confirm` only when the user requests onboarding/learning; consult `acs studio onboarding` before offering again. No opt-in by default.

## Profiles
`profiles/performance.json` defines generic defaults. Local selection is stored in ignored `.local/config.json`. Profiles do not change global environment variables or enable publishing.
