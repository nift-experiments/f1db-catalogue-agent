# Migration status

- Status: **complete** (implementation, verification, Linode benchmarks, report publication; 2026-12-29/30).
- Upstream pinned; Nift v4.24.0 SHA-256 43f8c7767b05923360f1ea9abf7c6754eb75179188ad608fa379af79aa637b92.
- Experiment C agent: 3,090 routes; complete cold 6.21 s; Nift full render 3.31 s; output 47.2 MB vs 59.9 MB faithful; incremental race-weekend Nift 0.35 s; exact restoration; report https://lab.nift.dev/sites/f1db/.
- Reproduce: see README.md, docs/BENCHMARKS.md and scripts/; verification reports are in verification/ and benchmarks/.
- Infrastructure: shared Linode deleted; total estimated campaign compute $0.79.
- Round two (Operation 1.80): `tools/f1dbprep` Go preparation, vm-strict templates, optional-content true; complete cold 1.782 s median; Nift full render 0.800 s; no-change 78 ms; race-weekend incremental 1.096 s; clean equality and exact restoration verified; negative controls 5/5. Evidence: `benchmarks/r2-*`.
