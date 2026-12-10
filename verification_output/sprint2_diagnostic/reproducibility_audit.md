# Sprint 2 Targeted Reproducibility Audit

## Evidence availability

The temporary diagnostic run directory from the prior execution is no longer present, and the two supplied attachment snapshots are inaccessible in this environment. Therefore, the newly generated `.joblib` bundle and executed diagnostic notebook cannot be line-diffed again without retraining. No retraining was performed for this audit.

The prior recorded diagnostic results remain authoritative for classification:

- Q10, Q50 and Q90 serialized booster-string equality: **FAIL**.
- All three booster strings differed from the committed candidate.
- Fold 3 raw predictions: exact equality, maximum absolute difference `0`.
- Fold 3 calibrated predictions: exact equality, maximum absolute difference `0`.
- Crossing flags: exact equality.
- Walk-forward metric rows: exact equality with committed `metrics.csv`.

Because the generated bundle is unavailable, exact differing serialized lines and a fresh structured tree/threshold/leaf diff are **NOT VERIFIABLE** in this run. The existing evidence proves a serialization-text mismatch but does not prove that the difference involved model metadata, native-library information, tree structure, thresholds, leaf values or feature ordering.

## Reproducibility classification

| Layer | Classification | Evidence |
|---|---|---|
| Byte-for-byte serialized text | FAIL | Original notebook Fold 3 equality assertion failed. |
| Structured model equality | NOT VERIFIABLE | Generated bundle is unavailable for structured comparison. |
| Numerical prediction equality | PASS | Raw and calibrated predictions matched exactly. |
| Evaluation metric equality | PASS | 1,080 walk-forward metric rows matched committed evidence exactly. |
| Functional forecasting correctness | PASS | Database-backed verifier passed for expanded and legacy models. |

A future platform-independent acceptance test should compare `dump_model()` tree structure, feature names/order, split features and thresholds, leaf values, objective/quantile parameters, and predictions using explicit tolerances. Suggested acceptance: identical feature contract/objective/tree topology; absolute prediction tolerance `1e-12` for the current deterministic case; metric tolerance `1e-12` for aggregate values. This proposal does not alter the existing strict assertion.

## Preserved evidence

The available committed reference metrics were copied without modification into `committed_reference/`. The prior temporary executed notebooks and generated diagnostic comparison files were not available to copy.
