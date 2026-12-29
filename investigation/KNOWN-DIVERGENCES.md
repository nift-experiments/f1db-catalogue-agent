# Known divergences

Original historical Formula One catalogue with compact normalised per-page records, a single shared template, lean asset publication and granular per-page contexts.

Documented divergences:
- Nift publishes static pages and shells; live data still requires an authorised data service (retained upstream backend or synthetic fixture server for testing).
- Upstream theme-specific JavaScript/CSS is replaced by a smaller shared Nift publication shell; article/documentation content, anchors, signatures, code examples and links are preserved and verified.
- Any additional divergence discovered during verification is recorded here with inherited/migration classification. Upstream inherited issues are not presented as migration-induced regressions.
- Round two optimisation: generated placeholder content shells are no longer emitted; `optional-content: true` lets Nift render the per-page templates directly from prepared contexts. Round-one output differed only by the generated placeholder HTML comment `<!-- Page shell only: ... -->` inside `<main>`; all catalogued content, routes, links, signatures and metadata are unchanged.
- Round two preparation uses the compiled Go tool `tools/f1dbprep` (pinned in `go.mod`/`go.sum`) with a content-addressed/stamp fast path for unchanged datasets. `scripts/prepare.py` remains as a reference fallback and produces semantically identical contexts and byte-identical rendered HTML.
