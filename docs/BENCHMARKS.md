# Benchmark summary — F1DB Historical Catalogue (agent-optimised)

Linode g8-dedicated-16-4 (4 vCPU, 16 GiB, us-sea), Nift v4.24.0, authentic F1DB v2026.23.0 data.

- Same 3,090 routes/coverage with compact normalised per-page contexts and a single shared `templates/page.html`.
- Complete cold 6.21 s (prepare 2.83 s + Nift 3.31 s + search 0.038 s + sitemaps 0.038 s), ~392 MiB tree RSS. Nift-only full render median 3.313 s (min 3.295 / max 3.314), 28.4 MiB tree RSS.
- Warm complete 6.03 s; no-op 84.0 ms; targeted 25.6 ms; content edit 84.9 ms; template edit 3.45 s; add page 121 ms; remove 40.1 ms; batch 112.6 ms. Output 3,176 files, 47,167,768 bytes (21% smaller than faithful); search 423 KB.
- Incremental release update 203 contexts: Nift 0.352 s, complete 2.63 s, clean equality true, restoration exact 3,175 files.
- Threads 1/2/4/8: 9.46/4.63/3.31/3.37 s. VM fallback 3.39 s; strict refused. Verification 3,090 routes, 0 broken links, negative 5/5, axe 0, Lighthouse 100 home / 98 accessibility driver.
- Complete/Nift full render do not beat 1.80 s; see report for stage breakdown and honest pit-stop verdict.
- Infrastructure: shared campaign instance, $0.79 total compute.
