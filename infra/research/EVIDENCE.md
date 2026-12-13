# Release evidence boundaries

The accepted integrated run had 371 passes and eight failures across 379 tests. The failures below are the first missing inputs reported by the corresponding tests. Further checks may require additional archived dependencies. The files are external to the release. Paths are relative to `FreightForcasting/data/simulated_live/` except for the Sprint 3 snapshots.

| Test | Required original evidence |
|---|---|
| test_supplied_snapshots_end_to_end | Repository-root `Data Collection/02_Raw_Data/Sprint3/vessels.csv` and `demurrage_costs.csv` with the pinned hashes and redistribution approval |
| test_archived_canonical_screen_parity | `2026-12-05-v2/statistical_comparison.json` |
| test_prior_protected_artifact_checksums | `phase_2_2/integrity.json` and authenticated referenced artifacts |
| test_archived_reference_artifact_checksums | `phase2_integrity.json` and referenced artifacts |
| test_full_v1_reference_replays_without_touching_archive | `2026-12-05/synthetic_freight_extension.csv` and the original V1 release |
| test_all_92_protected_hashes_match | `phase_4a/integrity.json` and its protected files |
| test_frozen_seed_and_baseline | `phase_4a/forecasts/research_only_unapproved_simulation_2026-12-06_asof_2026-12-05.json` |
| test_protected_file_checksums | `phase_4b/integrity.json` and referenced artifacts |

No historical hash or seal may be synthesized from a new run. The authenticated V2 seed is a separate three-file input for rolling forecasts. The seed alone cannot recover these archives. Database tests also need isolated test credentials, distinct cluster identifiers and a suitable disposable ledger. Exact historical publication IDs, run timestamps and execution logs require the original private ledger. New research runs verify behavior with their own identities.

The mentor demo uses synthetic data. Research outputs remain `RESEARCH_ONLY_UNAPPROVED_SIMULATION`. Operational use and formal full-evidence acceptance remain blocked.
