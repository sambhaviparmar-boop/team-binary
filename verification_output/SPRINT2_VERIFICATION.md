# FreightIQ Sprint 2 Verification

Status: **PASS for database/model verification and notebooks 1–4; notebook 5 has a reproducibility assertion failure but generated metrics match.**

## Completed

- Capesize CSV validation: PASS — 7,304 rows; original source: 14,608 rows.
- Database-backed `python -m FreightForcasting.verify_capesize`: PASS — 8 foreign keys, 24 expanded predictions, 480 legacy predictions, exact CSV/DB parity, supervised targets, chronological splits, point-in-time features and calibration.
- Experimental candidate: PASS — 720 predictions, horizons 1–60, quantile ordering valid.
- Notebook 1: PASS, 2.6 seconds.
- Notebook 2: PASS, 2.4 seconds.
- Notebook 3: PASS, 6.7 seconds.
- Notebook 4: PASS, 20.6 seconds; temporary trained model and metrics generated.
- Notebook 5 original: FAIL at Fold 3 frozen-booster string equality assertion after all three folds trained, 51.6 seconds.
- Notebook 5 diagnostic temporary execution: PASS for artifact generation; 1,080 metric rows, 723,240 predictions, 360 MAPE rows and 12 fold-window rows.
- Diagnostic result: all three booster strings differed, but raw/calibrated predictions had maximum absolute difference 0 and crossing flags matched.
- Reproduced walk-forward `metrics.csv`: exact match with committed evidence. Only timing fields and an `8.9e-16` MAPE-summary difference varied.

## Reproduced evaluation

| Model / slice | 30-day MAPE | 60-day MAPE | 30-day coverage | 60-day coverage |
|---|---:|---:|---:|---:|
| Frozen, all | 5.575% | 6.702% | 90.050% | 91.585% |
| Candidate, all | 5.501% | 6.670% | 91.244% | 92.869% |
| Candidate, Capesize | 6.566% | 8.258% | 94.478% | 92.131% |
| Lag-1, all | 6.595% | 7.700% | 78.905% | 81.339% |

Candidate served quantile crossings were zero. Walk-forward candidate all-scenario weighted MAPE was 7.568% at day 30 and 8.376% at day 60. No parameters were changed and no tracked model was overwritten.

The original notebook 5 failure is retained as a reproducibility finding. Executed notebooks and temporary artifacts are under `/var/folders/tv/fx5n2d2j19x71kv9_6455phr0000gn/T/vscode-agent-codex-sandbox-OLv1PV/freightiq-notebook.fRiCqC`.
