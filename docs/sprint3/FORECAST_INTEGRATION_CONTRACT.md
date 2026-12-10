# Sprint 3 Forecast Integration Contract

## Purpose and frozen-model boundary

The optimizer consumes forecasts through a small adapter around the existing
`FreightForcasting.forecast_inference.ForecastInference`. The adapter must not
retrain, alter, replace, recalibrate or widen the saved model bundle. Existing
forecast and ingestion behavior remains unchanged.

The source contract is
[`verification_output/sprint2_diagnostic/sprint3_forecast_contract.md`](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md).
The model has 12 trained route/vessel/commodity combinations, supports only
30- and 60-day horizons, returns Q10/Q50/Q90-style forecast values, and uses
`USD/DMT`. The target data is synthetic; BDI/BPI are synthetic proxies.
Forecast labels and source type must travel with every optimizer result.

## Request contract

The proposed adapter request is a validated object with:

| Field | Type / rule |
|---|---|
| `as_of_date` | ISO-8601 date for the point-in-time feature snapshot. |
| `route_id` | Exact trained route identifier, not a free-form route guess. |
| `vessel_class` | Exact trained categorical level. |
| `commodity` | Exact trained categorical level. |
| `horizon_days` | Integer; exactly 30 or 60. |
| `feature_snapshot` | Feature values derived only from observations available at `as_of_date`, in the model's saved 30-feature order, with saved categorical levels. Never accept target/future leakage. |
| `input_provenance` | Source IDs/references, data classification and snapshot timestamp/hash as available. |

The adapter either returns an envelope described below or a typed rejection.
It must not call `predict()` with manually invented categories, fill missing
features with defaults, or infer unsupported route/vessel/commodity
combinations. An unsupported request includes the exact tuple and reason.
Specifically, no Capesize-to-Haldia forecast may be synthesized.

The currently verified historical inference API may be used for regression
testing. A production/future as-of snapshot builder is a separate input
contract and must provide the same point-in-time guarantee; the optimizer must
not mistake a historical result for a current forecast.

## Forecast envelope

| Field | Meaning |
|---|---|
| `route_id`, `vessel_class`, `commodity` | Exact trained scenario key. |
| `as_of_date`, `target_date`, `horizon_days` | Forecast origin, target and 30/60-day horizon. Target date must equal origin plus horizon. |
| `q10`, `q50`, `q90` | Positive, ordered calibrated lower, median and upper rates. Names in the existing model result are `q10_cal`, `q50_pred`, and `q90_cal`. |
| `rate_unit` | Literal `USD/DMT`. Never omit or reinterpret as USD/WMT. |
| `target_data_type` | `synthetic`; do not label it observed. |
| `index_data_type` | `synthetic_proxy_not_historical_observation` for the BDI/BPI inputs. |
| `model_bundle_sha256` | SHA-256 of the exact frozen bundle used. |
| `calibration_sha256` | SHA-256 of the matching calibration sidecar when present. |
| `feature_contract_version` | Ordered model feature contract identifier/hash. |
| `input_provenance` | References and cutoff metadata for freight and market features. |

Reject nonfinite, nonpositive or unordered forecast values, invalid dates,
bundle/calibration mismatch, missing provenance, unsupported scenarios or
horizons, and features that fail the existing inference contract. Preserve
the current model's calibration behavior; the adapter must not sort or adjust
values to hide a model/contract defect.

## Expected-freight semantics

The Action Plan supplies an explicit three-point scenario approximation:
Q10/Q50/Q90 receive weights `0.3/0.4/0.3` (Action Plan §§1.3, 5.1 and 6.6,
pp. 3, 6, 9). The weights sum to `1.0`. This is a plan-defined discrete
approximation, not a probability inferred from the quantile labels and not a
statistically established mean of the predictive distribution. `q50` alone
is never the expected rate.

For a complete freight scenario set, the approximation is:

`weighted_rate = 0.3*q10 + 0.4*q50 + 0.3*q90`

The Action Plan requires crossing these rate cases with port congestion cases,
but does not state whether freight rates and congestion are independent. It
also gives no complete per-port congestion distribution; S5 supplies only a
Paradip `>5 days` condition with weight `0.15`. Do not multiply marginal
weights, fill the remaining congestion probabilities, or report total
expected freight-plus-demurrage cost until a complete joint-probability and
dependence policy is approved. Record the approximation and weights in every
run once that gate is satisfied. Until then, a request requiring the full
expected-cost objective returns `blocked_data`.

The Action Plan dependency inventory predates this checkout's verified
forecast package: the current frozen model supports 12 trained tuples and
30/60-day horizons. Its synthetic Capesize series cover Paradip and
Visakhapatnam; Capesize-Haldia remains unsupported. The Action Plan's older
BCI/BPI-proxy recommendation does not authorize fabrication or extrapolation
of a Capesize-Haldia forecast.

## Cargo and cost units

Convert chargeable quantity to DMT before multiplying by the forecast rate.
For explicitly measured WMT with known moisture basis and fraction:

`dry_tonnes = wet_tonnes × (1 − moisture_fraction)`

Otherwise reject conversion; no commodity-average moisture default is
permitted. Freight cost then has units:

`USD/DMT × DMT = USD`

Demurrage and other cost terms require approved currency, amount basis,
laytime/rate period and effective date. Normalize them to the same objective
currency and planning period with traceable exchange-rate/source policy if
currency conversion is needed. No tariff or exchange rate is currently
assumed by this contract.

## Example response shape (illustrative schema only)

The values below are placeholders, not actual forecasts or cost data. They
must not be used as input or acceptance evidence.

```json
{
  "contract_version": "1.0",
  "status": "forecast_ready",
  "scenario": {
    "route_id": "<supported-route-id>",
    "vessel_class": "<supported-vessel-class>",
    "commodity": "<supported-commodity>"
  },
  "as_of_date": "YYYY-MM-DD",
  "target_date": "YYYY-MM-DD",
  "horizon_days": 30,
  "forecast": {
    "q10": null,
    "q50": null,
    "q90": null,
    "rate_unit": "USD/DMT",
    "target_data_type": "synthetic",
    "index_data_type": "synthetic_proxy_not_historical_observation"
  },
  "provenance": {
    "model_bundle_sha256": "<digest>",
    "calibration_sha256": "<digest>",
    "feature_contract_version": "<version-or-digest>",
    "input_snapshot_id": "<snapshot-reference>"
  },
  "expected_cost": {
    "status": "blocked_until_expected_value_method_approved",
    "method_id": null,
    "scenario_weights": null
  },
  "rejections": []
}
```

Null values above are schema placeholders only. A successful response must
contain finite numeric forecasts; an unsupported/blocked response must carry
no fabricated forecast or zero-valued cost.

## Optimizer-facing result and failure behavior

The optimizer should receive the immutable forecast envelope, then separately
receive normalized cargo, physical constraints, cost schedules and their
provenance. An optimization result must preserve forecast envelope identity
and include:

- `optimal`, `feasible_limit`, `infeasible`, `unsupported`, `blocked_data`,
  `invalid_request` or `solver_unavailable` status;
- selected cargo-to-vessel-class/individual-vessel, port, berth, operating
  window and direct/lighterage/transshipment mode, if a valid solution exists;
- forecast, demurrage, waiting, port/handling and transfer cost breakdown,
  with currency and basis; objective rule/version and solver status/gap;
- excluded alternatives and hard-constraint reason;
- original and converted cargo quantity, moisture basis/conversion, where
  applicable;
- source references, verification/effective dates, data snapshot,
  model/calibration digest, solver version and run identifier.

Do not return a feasible plan if a required physical constraint was skipped
because data was missing. Do not present synthetic forecasts or candidate
routes as actual market conditions or operational permission.

## Contract tests

1. Frozen-bundle smoke test: valid supported tuple at 30 and 60 days yields
   finite positive values satisfying `q10 <= q50 <= q90` and `USD/DMT`.
2. Unsupported cases: Capesize Haldia, unknown route/vessel/commodity tuple,
   and unsupported horizon are rejected explicitly.
3. Provenance: synthetic classifications, as-of/target dates, feature order,
   model digest and calibration digest are preserved.
4. Point-in-time: altering observations after the as-of date does not alter
   that as-of forecast; target/future features are rejected.
5. Bundle integrity: mismatched calibration and bundle fail rather than
   silently falling back.
6. Units: known WMT/moisture input converts to the independently calculated
   DMT; missing/invalid moisture or basis rejects; USD/DMT is not multiplied
   by WMT.
7. Expected value: verify the Action Plan's exact three-point rate
   approximation against hand calculation; block total expected cost while
   congestion weights or freight/congestion dependence remain unspecified.
8. JSON: deterministic, versioned output includes explicit limitations and
   provenance, with no credential or secret fields.

## Phase 6 implemented API

The implemented adapter is
`optimization.forecast_adapter.FrozenForecastAdapter`. Source selection is
explicit:

```python
ForecastSource.DATABASE
ForecastSource.CSV
```

Database mode uses a read-only loader with `require_capesize=True`. CSV mode
uses `load_research_observations`, whose repository validation computes/checks
the Capesize and canonical dataset inputs. The adapter loads
`CAPESIZE_MODEL_PATH` once and reuses `ForecastInference.predict_history`.

The typed envelope is `optimization.schemas.ForecastDistribution`. It includes
raw and calibrated quantiles, assessment/target dates, horizon, `USD/DMT`,
model and calibration digests, feature-contract digest, explicit observation
source, synthetic classification, latest observation date and validation
status.

Cost integration functions are in `optimization.cost_calculator`:

- `build_forecast_freight_charge`
- `replace_freight_charge_with_forecast`
- `apply_forecast_freight_to_leg`
- `calculate_forecast_freight_cost`
- `calculate_forecast_informed_cost_scenarios`

An exact forecast-backed candidate is identified by route, vessel and
commodity. Unsupported legs are not assigned a forecast freight line. Mixed
development sources must remain explicitly classified in each cost line.
