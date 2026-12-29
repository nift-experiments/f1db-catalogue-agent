# Benchmark summary — F1DB Historical Catalogue (agent-optimised)

## Verification tooling (current scripts)

- `scripts/verify.py` derives expected values directly from the authentic F1DB v2026.23.0 JSON and checks all 3,090 pages: route/context parity, contexts and rendered HTML for every driver, constructor, circuit, Grand Prix, season, race, engine and manufacturer page, all 27,797 race results, 27,214 qualifying rows, 612 sprint rows, 22,867 pit stops, 26,034 grid positions, 17,343 fastest laps, driver and constructor standings, historical winners/poles/standings links, search entries, sitemap membership and exhaustive internal link/fragment targets. Numeric, null, tie and shared-car edge cases are handled conservatively; there is no row sampling.
- Local verification: faithful 18.016 s including cross-variant comparison (single-repo about 10.3 s), agent 18.181 s including comparison (single-repo about 9.3 s). Both directions report 3,090/3,090 contexts semantically equal, 3,090/3,090 HTML pages semantically equivalent, 0 issues and 0 broken links/fragments.
- `scripts/negative_controls.py` now covers 12 scenarios: missing page, broken link, broken fragment, race result/time, driver standings, constructor standings, qualifying lap time, historical winner relationship, search entry, sitemap entry, missing context and context data corruption. Local results: faithful 12/12 in 126.7 s, agent 12/12 in 109.0 s, exact restoration each time. Current receipts: `verification-report.json` and `verification/negative-controls.json`. The round-two benchmark receipt below records the earlier 5-scenario suite and is superseded for current script coverage.


## Round two (primary) — Operation 1.80 optimisation

Host: Linode g8-dedicated-16-4 (4 dedicated vCPU, 16 GiB, us-sea), Nift v4.24.0.
Dataset: authentic F1DB v2026.23.0 (85,397,843-byte JSON) and v2026.22.0 baseline, CC BY 4.0.

- Complete cold publication **1.782 s median** (range 1.778-1.800 s; prepare 0.989 s + Nift 0.794 s), ~432 MiB peak RSS. Under the 1.80 s target on the 4-vCPU G8 Linode.
- Nift-only full render (VM-strict, 4 threads) **0.800 s median**, 22 MiB peak RSS. Template engines: legacy 3.21 s, vm 0.808 s, vm-strict 0.805 s, all byte-identical. VM-strict admitted all 3,090 pages (3,090 stat lines, no fallback).
- Threads 1/2/4/8: 1.899/1.062/0.805/0.862 s (4 optimal). Complete no-change publication **78 ms** (cached prepare 10 ms + Nift no-op 67 ms).
- Race weekend v2026.22.0 -> v2026.23.0: 203 changed contexts; staged prepare 0.879 s, incremental Nift 0.165 s, complete incremental 1.096 s, exact restoration 1.137 s; clean-build byte equality true; 3,175 files restored exactly.
- Targeted forced single page 24.6 ms; content edit 89 ms; shared template edit 0.905 s; 25-context batch 95 ms. Output 3,176 files / 46.92 MB (compact agent contexts). Verify 3,090 routes, 0 broken links, negative controls 5/5 detected.
- Stretch targets not met: preparation ~0.99 s vs <0.5 s; complete incremental ~1.10 s vs <1 s. Cold and no-change targets met (1.78 s < 1.80 s; 78 ms < 200 ms).

Raw evidence: `benchmarks/r2-f1db.json`, `r2-incremental-*.json`, `r2-noop-complete.json`, `r2-verify-*.json`, `r2-negative-controls.json`.

## Round one (historical archive)


Linode g8-dedicated-16-4 (4 vCPU, 16 GiB, us-sea), Nift v4.24.0, authentic F1DB v2026.23.0 data.

- Same 3,090 routes/coverage with compact normalised per-page contexts and a single shared `templates/page.html`.
- Complete cold 6.21 s (prepare 2.83 s + Nift 3.31 s + search 0.038 s + sitemaps 0.038 s), ~392 MiB tree RSS. Nift-only full render median 3.313 s (min 3.295 / max 3.314), 28.4 MiB tree RSS.
- Warm complete 6.03 s; no-op 84.0 ms; targeted 25.6 ms; content edit 84.9 ms; template edit 3.45 s; add page 121 ms; remove 40.1 ms; batch 112.6 ms. Output 3,176 files, 47,167,768 bytes (21% smaller than faithful); search 423 KB.
- Incremental release update 203 contexts: Nift 0.352 s, complete 2.63 s, clean equality true, restoration exact 3,175 files.
- Threads 1/2/4/8: 9.46/4.63/3.31/3.37 s. VM fallback 3.39 s; strict refused. Verification 3,090 routes, 0 broken links, negative 5/5, axe 0, Lighthouse 100 home / 98 accessibility driver.
- Complete/Nift full render do not beat 1.80 s; see report for stage breakdown and honest pit-stop verdict.
- Infrastructure: shared campaign instance, $0.79 total compute.

## Round three

- Complete cold: median **0.9995 s** (3/5 runs under 1.00 s; runs 0.983–1.011 s), preparation 0.540 s, Nift 0.459 s; no-change 71 ms.
- Same streaming Go preparation and parallel race builders as faithful; exhaustive verification passes (3,090 routes/contexts/HTML, 0 broken links/fragments), 12/12 negative controls detected.
- Evidence: benchmarks/r3-f1db.json, verification/r3-verify.json.
