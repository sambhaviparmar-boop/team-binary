# Sprint 3 Readiness Report

## Overall decision

**Functional Sprint 3 development: READY WITH LIMITATIONS.**

The frozen Capesize engine loads, produces valid Q10/Q50/Q90 forecasts for all 12 supported scenarios at 30 and 60 days, preserves units/provenance, and has exact database/research-input and numerical forecast agreement. Sprint 3 optimization development may begin against this explicit forecast contract; no solver was implemented in this verification.

## Three separate readiness dimensions

| Dimension | Status | Decision |
|---|---|---|
| Functional readiness for Sprint 3 development | READY WITH LIMITATIONS | Use only the 12 trained scenarios and 30/60-day horizons; reject unsupported combinations. |
| Strict Sprint 2 reproducibility acceptance | FAIL | Original notebook 5 Fold 3 serialized LightGBM booster equality assertion failed. Predictions, crossings and metrics nevertheless matched exactly. |
| Real-world market-data validation readiness | BLOCKED | Approved observed BDI/BCI/BPI data is unavailable; current inputs are synthetic proxies. |

## Targeted serialization audit

The prior diagnostic established that all Q10/Q50/Q90 serialized strings differed, while raw and calibrated predictions matched exactly and all 1,080 walk-forward metric rows matched. The generated bundle and temporary diagnostic notebook are no longer available, so exact differing lines and structured tree/threshold/leaf classification are **NOT VERIFIABLE** without retraining. The strict failure remains a failure; it has not been reclassified as a pass.

## Forecast contract

- Model path and calibration sidecar: PASS.
- Quantile objectives/alphas: PASS — 0.1, 0.5, 0.9.
- Ordered feature contract: PASS — 30 features.
- Supported horizons: PASS — 30 and 60 days.
- Scenario coverage: PASS — 12 trained combinations.
- Quantile ordering and positivity: PASS.
- Units/provenance: PASS — USD/DMT, synthetic target data, synthetic BDI/BPI proxies.
- Unsupported scenarios: Capesize Haldia and any untrained route/vessel/commodity combination.

## Final classifications

- Sprint 1 database and migration: **PASS**.
- Python 3.13.17 pinned environment: **PASS**.
- Database-backed model verification: **PASS**.
- Notebook 5 strict serialized-model assertion: **FAIL**.
- Numerical/evaluation reproducibility: **PASS**.
- Structured serialization equivalence: **NOT VERIFIABLE** from retained artifacts.
- Official observed Baltic market validation: **BLOCKED**.
- Sprint 3 implementation: **NOT RUN**.

See [sprint2_diagnostic/reproducibility_audit.md](sprint2_diagnostic/reproducibility_audit.md) and [sprint2_diagnostic/sprint3_forecast_contract.md](sprint2_diagnostic/sprint3_forecast_contract.md) for the targeted evidence.

No production or commercial forecasting conclusion should be drawn from the synthetic research data.
