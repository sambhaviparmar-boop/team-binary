# Sprint 3 Unit Conversion Rules

## Weight bases

- `WMT`: wet metric tonnes, the physical cargo mass used by the current vessel
  capacity and draft approximation.
- `DMT`: dry metric tonnes, the rate basis used by the frozen Sprint 2 forecast
  (`USD/DMT`).
- Cargo request quantity must be positive and declare exactly one supported
  basis. No unit or basis is inferred from a number.

Let `M` be measured moisture in percent by wet mass. Only when `0 <= M < 100`
and the measurement/source basis is available may the implementation convert:

```text
DMT = WMT * (1 - M/100)
WMT = DMT / (1 - M/100)
```

The runtime helper requires a moisture value for a WMT↔DMT conversion; missing,
negative, non-finite or 100% moisture is rejected. Same-basis conversion does
not require moisture. The quantity is not rounded by this layer.

## Applying units

- Vessel usable cargo capacity, loaded quantity, draft-limited intake and
  lighterage shortfall are WMT in this phase.
- Freight forecast rates remain `USD/DMT`. A future forecast-cost calculation
  must first obtain DMT using measured moisture; this phase does not calculate
  freight cost.
- Vessel DWT is a distinct tonnes-DWT measure. It is not cargo capacity.
- LOA, beam, draft and tide height use metres; speed uses knots; congestion and
  transfer delay use days.
- Monetary inputs must have an explicit currency and unit basis. No currency
  conversion is implemented or assumed.

## Provenance and precision

Keep the original quantity, original basis, moisture percent, moisture source,
converted quantity and conversion rule together in future solver/API
explanations. No moisture data is present in the approved operational sources;
the demonstration's 8% value is explicitly synthetic. Do not convert a WMT
scenario into DMT, or claim a forecast-cost result, without measured moisture
evidence.
