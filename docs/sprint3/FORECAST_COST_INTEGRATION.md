# Sprint 3 Forecast Cost Integration

Phase 6 uses the frozen model median for deterministic freight:

```text
Q50 freight cost = billable DMT quantity * Q50 USD/DMT
```

For a WMT cargo with explicitly supplied moisture fraction `M`:

```text
DMT = WMT * (1 - M / 100)
```

Missing moisture rejects WMT-to-DMT conversion. Physical intake remains
wet-cargo/maritime-mass logic and must not be substituted for commercial
DMT conversion.

`build_forecast_freight_charge` creates a USD/DMT `CostParameters` charge
with synthetic forecast provenance. `replace_freight_charge_with_forecast`
replaces a direct candidate's freight charge without adding another freight
line. `apply_forecast_freight_to_leg` replaces an individual shipping leg
freight charge. `calculate_forecast_informed_cost_scenarios` preserves
non-freight lines and builds separate Q10/Q50/Q90 total-cost breakdowns.

The selection objective remains:

```text
minimize feasible candidate total_cost using Q50 freight
```

Q50 is the model median forecast, not an expected value and not a probability
weight. Q10 and Q90 costs are illustrative freight-rate scenarios, especially
for multi-leg plans; they are not calibrated joint portfolio intervals.

The full stochastic, congestion, CVaR and booking-time objective remains
unimplemented.
