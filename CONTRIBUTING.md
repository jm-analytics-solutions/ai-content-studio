# Contributing

Thanks for helping improve AI Content Studio. This is an alpha: small, well-tested changes beat large rewrites.

## Ground rules

- **No private data.** Never commit real brands, client material, personal memories, credentials, absolute personal paths or account identifiers. Use the synthetic fixtures (`examples/`, `tests/`) as the only source of sample content.
- **No surprise dependencies.** The core runs on the Python standard library. Anything new must solve a problem the existing stack cannot, and must be justified in your PR.
- **No new external-service requirements.** Notion, Google Drive, vidIQ and any other platform stay optional, host-owned connectors. Never add code or docs that asks users to create external accounts.
- **Consent and approvals are product features.** Do not weaken the learning/context consent gates, the campaign approval tokens or the fail-open bounded hooks.
- **Tests with scripted responses are plumbing checks.** Do not present them as validation of a live model's judgment.

## Development setup

```bash
git clone https://github.com/jm-analytics-solutions/ai-content-studio
cd ai-content-studio
python -m pip install -r requirements-mcp.txt   # optional: enables the MCP stdio tests
python -m unittest discover -s tests/unit -v
python tools/acs.py --json doctor
```

FFmpeg/FFprobe on PATH enable the media tests; Node.js enables the hook-launcher test. The full media rehearsal (`tests/acceptance/media_rehearsal.py`) additionally needs the optional media modules installed (see INSTALL.md).

## Making changes

1. Open an issue describing the problem and the acceptance criterion.
2. Keep the diff focused; run the full unit suite before submitting.
3. `python -m py_compile tools/*.py scripts/*.py hooks/*.py` and syntax-check any hook scripts you touch.
4. PRs: describe what changed, what was tested, and what remains untested. State explicitly if something was only validated offline.

By submitting contributions you agree they are licensed under the project's [Apache-2.0 license](LICENSE). Third-party code must keep its own license and attribution (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).

## Reporting problems

Bugs: open an issue with `acs studio diagnostics` output and a synthetic reproduction. Security issues: see [SECURITY.md](SECURITY.md) — do not open public issues for vulnerabilities.
