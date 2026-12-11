# Local brand data

This folder may contain private brand profiles, approvals and assets. It is ignored by Git. Distributable templates belong under `brands/template/` and must contain no real brand identity, external page IDs, credentials or commercial assets.

## Recommended layout (optional, adapt to what you already have)

If you do not already have a working organization, a brand folder can grow gradually as work needs it — nothing below is required up front:

```text
brands/<slug>/
  brand.json        identity, tone, rules, unknowns (from brands/template/)
  assets/           logos, fonts, approved images and clips
  products/         product notes, prices and availability the user confirms
  media/            photographs and videos provided for campaigns
  ideas/            content ideas and hooks
  campaigns/<name>/ one folder per campaign: scripts, research, selections,
                    previews, final exports and what was learned
```

The framework's memory references the user's own files. It does not move, delete or reorganize them, and it creates a folder only when authorized work needs it. If your brand already lives in another structure — or in another tool you authorize — keep it there and work against the original paths instead of duplicating material. When a brand fact is confirmed, `acs studio brand set <slug> --name ... --market ...` records the short local profile used for continuity.
