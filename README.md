# F1DB Historical Catalogue — agent-optimised

Independent Nift Labs experimental migration. **Unofficial and unaffiliated** with f1db/f1db; do not imply affiliation or endorsement.

- Variant: **agent-optimised**
- Upstream: [f1db/f1db](https://github.com/f1db/f1db) at `1d456ade96225c8b2a104e5c026169a2ffbee0a2`
- Nift: **v4.24.0** (SHA-256 `43f8c7767b05923360f1ea9abf7c6754eb75179188ad608fa379af79aa637b92`)
- Licence: AGPL-3.0-or-later (code), CC BY 4.0 (data)

Original historical Formula One catalogue with compact normalised per-page records, a single shared template, lean asset publication and granular per-page contexts.

## Architecture

See `MIGRATION.md`, `investigation/BASELINE.md`, `investigation/STATUS.md`, `investigation/KNOWN-DIVERGENCES.md` and `HANDOVER.md`. Read `AGENTS.md` before editing. This repository was initialised with `nift init --migration`.

## Reproduction

```sh
# Nift v4.24.0 is required; set NIFT_BIN if it is not on PATH.
go version                     # Go 1.22+ to build the pinned preparation tool
bash scripts/build_prep.sh     # builds bin/f1dbprep from tools/f1dbprep
F1DB_JSON=/path/to/f1db.json python3 scripts/build.py --cold --data "$F1DB_JSON"
python3 scripts/verify.py --data "$F1DB_JSON"  # independent source-to-output verification
python3 scripts/verify.py --data "$F1DB_JSON" --compare ../f1db-catalogue  # optional cross-variant comparison
python3 scripts/negative_controls.py           # 12 injected-defect scenarios
```

Round two uses the compiled Go preparation stage (`tools/f1dbprep`, pinned by `go.mod`/`go.sum`), generated page contexts, `optional-content: true`, and Nift's `vm-strict` template engine. The Python preparation script remains as a reference/fallback.

`scripts/verify.py` independently re-derives counts, rows, standings, relationships, search entries and sitemap membership from the pinned F1DB JSON and verifies all 3,090 contexts and HTML pages, plus exhaustive internal links and fragments. Full row checks are exhaustive (no sampling; local wall time is about 10 s single-repo and about 18 s with cross-variant comparison). `scripts/negative_controls.py` demonstrates 12 deliberate-defect scenarios with exact baseline restoration (about 2 minutes locally); receipts are written to `verification/`.

Measurement boundaries, raw evidence and benchmark results are recorded in `docs/` and in the operation campaign workspace. Do not compare a Nift publication stage against a dynamic Next.js/Sphinx serving stage without noting the difference.

## Attribution

See `ATTRIBUTION.md`. Upstream licence texts are retained in this repository.
