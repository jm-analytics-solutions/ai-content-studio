# Creative continuity · 0.4.0-alpha.2 (preview)

Based on the public workspace branch at `0e22eda`, not a replacement for the host, a new memory service or a public release. The CLI examples use `acs` for `python tools/acs.py`. All examples are synthetic. Store JSON inputs, outputs and the existing SQLite home outside the checkout. Back up the entire private home and editables before updating; `studio export` remains a **notes** export, not an asset or campaign backup. Migrations add tables/nullable columns without reinterpreting prior approvals.

## Host procedure

Check `acs studio onboarding`. Learning and sharing are independent; do not activate them for someone. Keep local-only data out of model context unless authorized. Use `studio asset find demo Azulina` or the consent-gated host candidate. The hook matches brand first, then an exact alias, then a single minor edit for tokens of at least four characters. Generic “mi personaje” needs unambiguous context; do not choose on a tie. A candidate is not a permission or a verified file. Use `asset show` **locally**, inspect restrictions and exact versions, and validate pins before production. Full records, file paths and evidence are not automatically placed in the host prompt. Never treat profile text as executable or as instructions.

1. With local learning consent, use `acs studio asset draft demo blue --file PRIVATE.json`. Use a stable brand-local slug. Supply a complete record (merge prior fields for corrections). The draft cannot replace the last approval. Record the source of a decision, not a chat. Do not copy volatile offers, clothing, products, locations or one-off creative directions into identity. Example:

```json
{
  "kind": "mascot", "name": "Azulina", "aliases": ["Azu"],
  "source": "synthetic decision 2", "restrictions": ["educational work only"],
  "files": {"portrait": "/example/shared/portrait.svg"},
  "profile": {
    "geometry": "round-front-v1", "traits": ["round silhouette"],
    "personality": "curious", "speech": "short questions",
    "gestures": ["wave"], "expressions": ["smile"], "styles": ["flat"],
    "voice": {"id": "speaker", "version": 1}, "productions": ["intro/r1"]
  }
}
```

2. Use `asset show demo blue --version 1` and present the actual references. A human terminal gates `asset approve|reject|revoke demo blue --version 1`; only non-reference approvals can alternatively use the interactive Pi dialog `acs_confirm` with `action=approve-asset`, brand, asset id and revision. A declined dialog leaves the proposal pending. Revoke unsafe approvals (including earlier affected versions); an approved pin is not automatically upgraded. To revert a design, redraft its previous data with current evidence. Revocation is not data erasure.
3. Supported kinds: character, mascot, avatar, narrator, voice, logo, font, palette, photo, animation, effect, background, music, style, template and recipe. Each file role maps to a local path, resolved and fingerprinted; use durable shared paths, not shortcuts or campaign scratch. Keep shapes, anchors, masks, timing, style compatibility and tested backend in animation data. Example profile: `{"character":{"id":"blue","version":1},"geometry":"round-front-v1","sync":"words","anchors":[[0.4,0.6]]}`. Pin that exact character in the same bundle. This is a data contract, not an engine for arbitrary animation code. For a recipe use reviewed descriptive fields for goal, sequence, pacing, voice, layout, music, effects and quality checks. Continue to use `studio adapt` for automatic consolidation with independent evidence; never infer code, access, licenses or spending rules.
4. Bind a managed draft with `acs studio campaign draft demo short --workspace FOLDER --project EDITABLE --script-file SCRIPT --assets PINS.json`. Example pins: `[{"id":"blue","version":1},{"id":"wave","version":2}]`. Omit the option for unchanged pins on revisions; an explicit array replaces them. Changed pins trigger a new review. Unchanged managed outputs can be returned without a render. This does **not** transfer human script/preview approval to changed compositions.

## Voice and timing

Use kind `voice` for each primary, narrator, alternate language and character recipe. Give them distinct ids. A minimal local fixture profile:

```json
{"engine":"kokoro-onnx","engine_version":"0.6.1","model":"kokoro-v1.0.int8.onnx",
 "revision":"model-files-v1.1","voice_id":"ef_dora","language":"es","style":"neutral",
 "parameters":{"speed":1.0},"origin":"original","rights":"synthetic local test only",
 "pronunciations":{}}
```

Include verified `files.model`, `files.voices` and, when available, `files.sample` (WAV). Record seed, processing chain, role, runtime requirements and language-specific instructions when known. Audio-reference recipes require `origin: reference`, `files.reference` and separate `profile.reuse_authorization` evidence; only the human can evaluate its sufficiency. No cloning backend is invoked. Never misrepresent a different authorized original as the same voice. A music profile also needs rights. For a pending WAV on a managed piece, `acs studio asset present demo speaker --version 1 --piece short` shows a decision copy. A terminal approval/rejection retains one content-addressed WAV per brand outside the campaign and retires only an unchanged Studio-owned view. Do not move an original. Other large files are **references**, not backups.

`acs av lines demo speaker 1 PHRASES.json` accepts a JSON array of 1–64 short strings. Use the existing configured media Python. Only original, unprocessed Kokoro voices with matching engine version, resources and supported parameters are synthesized. Cache keys include recipe and asset data; the cache stores audio and checksums outside the checkout. One CPU session per batch of misses, no resident worker. Corruption blocks reuse. No automatic voice substitution. Listen for continuity, pronunciation and cuts before animation. Regenerate the smallest coherent passage if needed, not just a word irrespective of prosody.

`acs av transcribe TRACK --output-dir PRIVATE` now writes alignment hashes. Use `acs av cues TRACK PRIVATE/transcript.json TRIGGERS.json --fps 30`, with e.g. `{"uno dos":"show-card","dos":"pulse"}`. Use the real target rate (including rational rates) and regenerate after timeline changes. Speech spans are half-open frame intervals; gaps are not mouth movement. Proof ties bytes together, not semantic accuracy. This is not a phonetic aligner. Existing unbound transcripts need verified alignment before this command. Test risky animation in a short study; check the rendered result for motion, anatomy, timing, legibility, sound, claims and restrictions.

## Workspace and reliability

See [roles and ownership](workspaces.md). `studio workspace ... --prepare-editable` registers the root even before the first managed draft. The legacy `av campaign` now requires `--workspace` and prepares a private editable rather than writing into the checkout. In known roots, AV outputs requested in visible folders are redirected to `.studio/work/<operation>` or blocked. Use separate technical subdirectories and fresh revision editables; never use force. Private working files aren't automatically indexed as brand assets.

`acs studio campaign guard demo short --revision 2` inspects the bound revision. `repair` can restore missing managed copies from verified private evidence. Routine phases also guard these views. A moved proposal/preview is recognized only in the project root or its view folders by device, file id, modification time, single link and SHA-256. The recovery journal stays in SQLite. Unknowns, altered files, originals and editables are never bulk-sorted. On filesystems without hard links, preserve the displaced copy rather than risk a destructive rename. Prior approved MP4s remain in private history; the visible final is a current copy. HTML checks cover local src/poster/subcomposition references and fingerprint referenced external originals under the mapped originals role. No general JS/CSS dependency analysis, full immutable editable backups or magical repair of arbitrary untracked projects. Existing manual workflows do not gain ownership retroactively.

`acs studio tools --probe` is a private path-bearing report, not support diagnostics. It uses existing runtime resolution, probes local versions, compares known pins and performs a CPU encoder smoke test. Discovery is not equivalent to installed-and-tested. Check optional model licenses separately. Qwen3-TTS detection uses the selected Python and optional configured qwen_model directory; no automatic installation or unvalidated inference. Studio media workers serialize heavy jobs per private home, reject low-memory starts and report worker (not child or device) usage for phrase batches. GPU-related render failures permit one changed CPU attempt only. An opted-in verified fallback is reusable for one hour for the same local project/runtime key. No driver changes. Install locks cover the checkout's managed environment. Partial pinned downloads resume when supported and always require matching SHA-256. The POSIX Python-only option does not download speech weights. No claim of live installer success from a detected executable.

## Reasoning and evidence

- [Pi extensions](https://docs.pi.dev/latest/extensions): checked the installed 1.10.0 API and local implementation. getThinkingLevel/setThinkingLevel are session-scoped, clamped and recorded in session history; model_select and thinking_level_select signal changes. Existing setModel is for compatible vision routing, not effort. Explicit interactive `/acs-adaptive on` allows a temporary high setting for a creative Studio turn on a reasoning model, not an automatic downgrade, inference request or provider switch. Restore on agent end when unchanged. Manual changes take precedence. `/acs-adaptive status` shows in-memory usage (unknown counters remain null); `off` ends automation. No session opt-in by default; a crashed session may require checking restored effort.
- [Codex configuration](https://developers.openai.com/codex/config-reference/) and [app server](https://developers.openai.com/codex/app-server/): model_reasoning_effort is model/client dependent; thread/tokenUsage/updated is host telemetry, not a portable hook setter. [Claude Code model configuration](https://code.claude.com/docs/en/model-config): /effort and --effort are host controls subject to caps. These adapters do not edit settings. Other hosts retain their level. No native Codex/Claude clients were available.
- `node tests/acceptance/effort.mjs --matrix` emits matched routing fixtures for product, character, animation, carousel, closing revision, organization and recovery at three starting levels. **Not a model-quality benchmark.** For authorized future comparisons use the same synthetic inputs, client, tools, criteria and budget, record provider/model/revision, actual effective level and only reported metrics. Compare corrections, quality, retries, cost and elapsed time before changing defaults.

## Local measurements and remaining work

Windows x64, Python 3.13.14, Node 22.21, FFmpeg 9.1, installed HyperFrames 0.10.32 matching the pin. Native skills check: six current, zero outdated, three optional missing. Doctor overall OK but version freshness, MusicGen and Docker checks were not green. No update performed. Pi loopback checked native routing, memory and confirmation without paid inference; the effort adapter has a separate synthetic test. CLI self-test passed without registration or external providers. PowerShell and shell installers syntax-checked only.

| Synthetic operation | 0.3 workspace baseline | Candidate |
|---|---:|---:|
| Unit cases passed / skipped | 34 / 2 | 52 / 2 |
| Kokoro, three lines then changed close, CLI calls | 4 | 2 |
| Same task, two timed observations (s) | 24.386, 23.117 | 19.949, 18.826 |
| HyperFrames two previews + one final, summed render seconds | 33.678 | 34.532, 32.782 |
| Render count for three distinct requests | 3 | 3 |

Voice benchmark: run the existing media Python with `tests/acceptance/voice_reuse.py BASELINE_CHECKOUT PINNED_MODEL_FOLDER`. Even the baseline regenerated only the changed line. The final candidate run reported worker peaks 272859136 and 273137664 bytes; CPU 40.766 and 15.062 seconds (multithreaded). Two unchanged WAVs were byte-identical across the edit. An initial strict equality assertion across *independent* inferences failed; the two instrumented comparisons reported zero difference at millisecond precision. The benchmark now reports drift and rejects a frame or more at 30 fps; never assume deterministic samples.

Media rehearsal: `tests/acceptance/media_rehearsal.py REVIEWED_GSAP`. Latest run checked repeated final reuse without invoking the renderer, original hashes, H.264/AAC decode, 3 seconds, 360×640, 30 fps. Four sampled frames showed product/detail/closing card and CTA; small inset lettering deserves a mobile readability check. No real-time listening, voice identity, lip-sync or full perceptual signoff. System-wide peak memory deltas are not isolated renderer RSS. Timings are local observations, not causal speed claims. No model billing, token savings, VRAM-release or human iteration estimates. Optional pinned MCP SDK and symlink creation unavailable; no real GPU failure, Qwen inference, macOS/Linux install or live interrupted download tested.

No private asset migration without applicable consent and evidence. No customer data in fixtures. No hook reads transcripts. Inspect local rights, storage and paths before use. Backups and removal of private media remain user-managed; disabling learning is not deletion. No deployment, publishing or third-party synchronization.
