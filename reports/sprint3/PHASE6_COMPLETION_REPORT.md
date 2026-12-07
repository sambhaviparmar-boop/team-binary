# FreightIQ Sprint 3 Phase 6 Completion Report

## Summary

Phase 6 connects the existing frozen Capesize-inclusive Sprint 2 forecast
engine to the deterministic Sprint 3 optimization interfaces. It does not
retrain, replace or modify the frozen model. It loads the Capesize-inclusive
bundle explicitly, derives the support matrix from observations, rejects
unsupported exact tuples and horizons, preserves Q10/Q50/Q90 provenance, and
uses calibrated Q10/Q90 bounds with Q50 as the Q50-based objective rate.

No migration 004 write was performed. No stochastic scenario weighting,
congestion probability, CVaR, booking-time choice or Sprint 4 implementation
was added. S1-S10 remain unexecuted.

## Acceptance criteria

Final executed total: **112 Sprint 3 tests passed**.

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Frozen bundle loads through Capesize-inclusive path | PASS | `FrozenForecastAdapter` loads `quantile_models_capesize.joblib` once per adapter instance. |
| Model/checksum and calibration metadata preserved | PASS | Model SHA-256 `8983db...cee7c6`; calibration SHA-256 `8cb7db...e1538`; calibration/provenance are returned in distributions. |
| Exact 12-scenario support matrix | PASS | 12 exact tuples derived from observations and tested against the documented matrix. |
| 30/60 horizons | PASS | Both horizons return ordered predictions for all 12 tuples at 2025-09-01. |
| Quantile ordering and positivity | PASS | Calibrated Q10 <= Q50 <= calibrated Q90 and positive values enforced. |
| Unsupported tuple/horizon rejection | PASS | Unknown route, category, commodity, horizon and Dhamra/Capesize-Haldia requests reject explicitly. |
| Point-in-time cutoff | PASS | Adapter uses `predict_history` with observations only at/before origin and rejects stale/future-as-of requests. |
| WMT/DMT conversion | PASS | WMT-to-DMT requires moisture and uses `WMT*(1-moisture/100)`; missing moisture rejects. |
| Correct Q50 freight arithmetic | PASS | USD/DMT forecast rate is multiplied by DMT cargo quantity in cost integration tests. |
| Independent forecast cost verification | PASS | `verify_forecast_cost_arithmetic` independently recomputes DMT and three total-cost scenarios. |
| Forecast-informed MILP/oracle agreement | PASS | Synthetic Panamax direct forecast candidate solves and matches the direct oracle. |
| Direct and transfer regressions | PASS | Both existing demonstration CLIs returned `OPTIMAL` and independently verified their synthetic results. |
| Existing forecast verifier | PASS | 8 foreign keys, 24 expanded and 480 legacy predictions passed; CSV/DB, targets and point-in-time features matched. |
| Database/CSV equivalence | PASS | The existing verified forecast verifier confirmed database/research CSV parity and frozen predictions. |
| Stochastic optimization | NOT RUN | Quantile weights, congestion probabilities and joint distribution intentionally excluded. |
| Operational readiness | BLOCKED | Historical synthetic forecasts, synthetic vessel/port/cost data and draft requirements are not operational evidence. |
| S1-S10 acceptance | NOT RUN | Official numeric acceptance cases remain unexecuted. |
