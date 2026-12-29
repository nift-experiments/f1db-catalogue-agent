# PARITY-CONTRACT.md

What "parity" means for THIS migration.

- [x] route parity
- [x] generated-file parity
- [x] content parity
- [ ] browser/visual parity (viewports):
- [ ] runtime/interactive behaviour
- [ ] keyboard/accessibility behaviour
- [ ] redirects
- [x] search/indexing
- [ ] downloads/exports

Equality rule per item (byte vs semantic):
- Route parity: exact 3,090-route set from F1DB v2026.23.0 (no missing or extra HTML pages/contexts).
- Content parity: semantic equality against the pinned F1DB JSON source for all contexts and rendered HTML pages, plus semantic equality between faithful and agent variants (`--compare`). Agent compact HTML may omit secondary presentation columns while its full context remains semantically equal; shared source facts are checked on both.
- Search/indexing: exact 3,000 source-derived search entries and exact sitemap membership for all routes.
- Links/fragments: every internal href/src resolves and every fragment target exists.

Allowed divergences: see `KNOWN-DIVERGENCES.md`.
Parity command(s): `python3 scripts/verify.py --data /tmp/f1db.json --compare ../f1db-catalogue` and `python3 scripts/negative_controls.py`.
Reference used for comparison: pinned F1DB v2026.23.0 JSON and the sibling variant repository; see `BASELINE.md`.
