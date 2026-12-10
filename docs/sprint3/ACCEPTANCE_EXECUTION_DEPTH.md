# Acceptance Execution Depth

| Scenario | Physical | Tide/Transfer | Forecast | Joint | Scenario Cost | SCIP | Oracle |
|---|---|---|---|---|---|---|---|
| S1 | Component | Transfer fixture/precomputed | No | No | Precomputed | Synthetic stochastic | Yes |
| S2 | No | No | No | No | No | No | No |
| S3 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S4 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S5 | No | No | No | No | Precomputed | Stochastic | Yes |
| S6 | Schedule/booking component | No | Frozen adapter | No | No | No | No |
| S7 | Schedule component | No | Frozen adapter | No | No | No | No |
| S8 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S9 | No | No | No | No | Precomputed | Stochastic | Yes |
| S10 | Deterministic | No | No | No | Deterministic | Deterministic | No |

"Precomputed" stages are not classified as independent end-to-end acceptance
coverage. S2 is blocked.
