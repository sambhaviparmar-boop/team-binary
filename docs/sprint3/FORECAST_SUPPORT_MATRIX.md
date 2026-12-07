# Sprint 3 Frozen Forecast Support Matrix

The support matrix is derived from the verified 21,912-observation research
snapshot and restricted to scenarios recognized by the frozen Capesize
bundle. It contains exactly 12 exact route/vessel/commodity tuples:

| Route | Vessel | Commodity |
|---|---|---|
| AUS-HYD-HLD | Handymax | thermal_coal |
| AUS-HYD-HLD | Supramax | thermal_coal |
| AUS-HYD-PRD | Panamax | coking_coal |
| AUS-HYD-PRD | Panamax | thermal_coal |
| AUS-HYD-PRD | Supramax | thermal_coal |
| AUS-HYD-PRD | Capesize | coking_coal |
| AUS-HYD-PRD | Capesize | thermal_coal |
| AUS-HYD-VIZ | Panamax | coking_coal |
| AUS-HYD-VIZ | Panamax | thermal_coal |
| AUS-HYD-VIZ | Supramax | thermal_coal |
| AUS-HYD-VIZ | Capesize | coking_coal |
| AUS-HYD-VIZ | Capesize | thermal_coal |

Only horizons 30 and 60 are supported. Route identifiers are forecasting
route codes, not database trade-lane IDs, port IDs or berth IDs.

Explicit exclusions:

- Capesize Haldia.
- Dhamra route forecasts.
- Unknown routes and unknown categories.
- Unsupported commodities.
- Unsupported vessel classes.
- Horizons other than 30/60.
- Missing observations or insufficient feature history.
- Substitute predictions based on another route, commodity or vessel class.

The 2025-09-01 origin is supported by the historical snapshot. It is a
retrospective demonstration only, not a current market forecast.
