# Market replay methodology

This bounded development run uses the frozen Sprint 2 forecast bundle and
checksummed synthetic freight history for Panamax coking coal on AUS-HYD-PRD.
The live database parity gate is run separately. The replay builds information
at each 2025 origin, reads the exact-date spot, runs B0/B1, constructs weighted
30/60-day booking alternatives and optimizes with SCIP. The independent oracle
checks the selected booking decision. Only after selection does replay retrieve
the price at the selected offset. The three decisions use the same cargo and
normal-case non-freight cost for retrospective evaluation.

The [training manifest](../../FreightForcasting/data/processed/capesize_evaluation/training_manifest.json)
records 2021–2023 training, January–June 2024 iteration selection, July–December
2024 calibration, and calendar 2025 testing. These are post-fit test-period origins,
but 2025 was previously inspected; this is not a new untouched holdout. The data
and non-freight terms are synthetic: no realized contract, operational delay,
route-wide or commercial savings claim is supported.

See the [replay evidence](../../reports/sprint3/market_replay_results.csv) and
[comparisons](../../reports/sprint3/FINAL_BASELINE_VERIFICATION.md).
