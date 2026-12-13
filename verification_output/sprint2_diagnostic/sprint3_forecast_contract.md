# Sprint 3 Forecast Contract Audit

Status: **READY WITH LIMITATIONS for Sprint 3 development.**

- `CAPESIZE_MODEL_PATH` loads successfully.
- Saved calibration JSON matches the frozen model SHA-256.
- Three quantile models load with `objective=quantile` and alpha values 0.1, 0.5 and 0.9.
- The saved feature contract contains 30 ordered features.
- Supported horizons are 30 and 60 days.
- All 12 trained scenario combinations produce valid positive Q10/Q50/Q90 forecasts.
- Quantiles are correctly ordered for all tested forecasts.
- Units are `USD/DMT`; target data is synthetic and BDI/BPI are synthetic proxy inputs. BCI is outside the feature contract.
- Database and research CSV inputs were previously proven equivalent by `verify_capesize.py`.

Supported scenarios are the 12 combinations present in the verified data. Capesize supports Paradip and Visakhapatnam with thermal/coking coal; Capesize Haldia and any untrained route/vessel/commodity combination are unsupported. The optimization solver must reject unsupported combinations explicitly.

No Sprint 3 solver was implemented.
