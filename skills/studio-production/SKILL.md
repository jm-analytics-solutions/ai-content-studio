---
name: studio-production
description: Plan or produce a brand campaign, storyboard, audiovisual preview, captions, or final delivery with versioned approvals.
---

# Generic content-production workflow

## Trigger
Use for a new content/video campaign or a production handoff. Do not treat this skill as a brand guide or as authorization to publish.

## Inputs
Project/brand identifier, audience, platform, desired outcome, assets and rights, approvals, delivery format, resource/cost constraints. Keep each project's profile/assets in its isolated local data folder.

## Stages
1. **Brief:** define audience, intended action, platform, format, measurable objective, boundaries and unknowns. Keep assumptions explicit.
2. **Research:** use dated, attributable sources. Optional external research providers must state cost and be approved before paid calls.
3. **Script/storyboard:** propose a hook, sequence, spoken/text content, timing and source of every claim. Hold for human approval when the request requires it.
4. **Media selection:** inventory files read-only, note provenance/rights, select with rationale and preserve originals.
5. **Production:** submit the draft with `acs studio campaign draft` (see `INSTALL.md` for the CLI). Enforce the engine's exact revision gate for a preview, then a second gate for final output. Only the human may approve: in Pi, show the proposal or actual preview first, then call `acs_confirm` for that exact revision. If the host lacks a verified UI, use the human terminal fallback. Do not use the legacy raw render to bypass either gate. Do not switch editor/provider silently.
6. **Quality control:** review representative frames, typography, accessibility, audio, captions, claims, aspect ratio, playback and codecs. State what was visually inspected, measured, transcribed or listened to; do not claim a check that was not performed.
7. **Handoff:** provide editable sources, validated export, review notes and unresolved approvals. Publishing and account changes stay manual unless separately authorized.

## Safety
- Never mix brand profiles or assets.
- Never invent product facts, endorsements, licensing or performance claims.
- Never overwrite originals or publish/schedule automatically.
- Never start a paid generation without explicit per-request consent and a cost quote.
- Mark synthetic/altered media where material to interpretation.
