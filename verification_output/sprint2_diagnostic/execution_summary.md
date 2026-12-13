# Sprint 2 Diagnostic Execution Summary

| Run | Result | Duration | Notes |
|---|---|---:|---|
| Notebook 1 | PASS | 2.6 s | Executed outside repository. |
| Notebook 2 | PASS | 2.4 s | Executed outside repository. |
| Notebook 3 | PASS | 6.7 s | Feature artifacts generated outside repository. |
| Notebook 4 | PASS | 20.6 s | Temporary candidate model and metrics generated. |
| Notebook 5 original | FAIL | 51.6 s | Strict Fold 3 serialized-booster equality assertion. |
| Notebook 5 diagnostic copy | PASS with diagnostic substitution | ~52.1 s | Generated 723,240 predictions and 1,080 metric rows; original source was not modified. |

The temporary run directory was cleaned up before this targeted audit. Standard local Jupyter kernel transport warnings were observed; no LightGBM native import error occurred.
