# FreightIQ notebook guide

Read the notebooks in this order. They are preserved research records; their
outputs were not rerun or cleared during the folder move.

| Order | Notebook | What it covers |
|---|---|---|
| 1 | [Dataset inspection](01_data_understanding/01_dataset_inspection.ipynb) | Schema, missing and duplicate values, date continuity, outliers and calibration fields. |
| 2 | [Exploratory analysis](01_data_understanding/02_exploratory_data_analysis.ipynb) | Rate patterns by route, vessel and commodity, plus BDI/BPI relationships. |
| 3 | [Feature engineering and splits](02_feature_engineering/01_feature_engineering_and_splits.ipynb) | Lag/rolling/calendar features, targets and chronological datasets. |
| 4 | [Quantile candidate training and calibration](03_model_training_experiments/01_quantile_candidate_training_and_calibration.ipynb) | Experimental 1–60-day LightGBM candidate, interval calibration and comparison with the frozen model. This is not the active 30/60-day production bundle. |
| 5 | [Walk-forward evaluation](04_model_evaluation/01_walk_forward_backtesting.ipynb) | Three expanding-window evaluations of the experimental candidate. |

The checked-in notebooks cover data inspection, EDA, feature engineering,
candidate training/calibration and walk-forward evaluation. The repository
does not contain separate notebooks for every model family or experiment named
in older planning material.

## Running notebooks

Notebook cells locate the repository root by finding
`FreightForcasting/freight_data.py`, so the new notebook folders do not change
their dataset or model path anchors. Training and backtesting notebooks use
`FREIGHTIQ_NOTEBOOK_RUN_DIR` to isolate generated outputs. Use a fresh
temporary run directory; do not rerun model-training cells merely to inspect
the saved model.
