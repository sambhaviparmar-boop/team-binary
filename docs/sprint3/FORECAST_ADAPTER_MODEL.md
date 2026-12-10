# Sprint 3 Forecast Adapter Model

`optimization/forecast_adapter.py` provides `FrozenForecastAdapter`, an adapter
around `FreightForcasting.forecast_inference.ForecastInference`.

## API

```python
ForecastSource.DATABASE
ForecastSource.CSV

adapter = FrozenForecastAdapter(source=ForecastSource.CSV)
distribution = adapter.predict_distribution(
    route_id,
    vessel_class,
    commodity,
    as_of_date,
    horizon_days,
)
```

The source is explicit. Database mode calls the read-only
`load_freight_observations(require_capesize=True)` path. CSV mode calls the
checksummed research CSV loader. The adapter loads the frozen model once and
reuses it. The implementation explicitly loads
`FreightForcasting.forecast_inference.CAPESIZE_MODEL_PATH`; it never falls back
to the legacy bundle.

The frozen model is SHA-256
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`. Its
calibration sidecar is
`8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538`.

The adapter uses `predict_history`, which first builds features only from
observations at or before the requested origin. It checks exact route, vessel
and commodity membership, exact horizon support and target date. It rejects
nonfinite/nonpositive/unordered model output rather than correcting crossing
or positivity defects.

Returned distributions preserve raw Q10/Q50/Q90 and calibrated Q10/Q90 values.
Served uncertainty bounds are calibrated Q10 and calibrated Q90. The model
median `q50_pred` is the Phase 6 deterministic freight rate.

Historical observations are synthetic. An as-of date later than the snapshot
raises `StaleForecastDataError`; an origin without sufficient lag history
raises `InsufficientForecastHistoryError`.
