# S1-S10 Fixture Readiness

This document separates formal acceptance readiness from synthetic development readiness. No S1-S10 scenario is executed or passed here.

| ID | Objective | Support | Values available | Missing/blocker | Synthetic fixture status |
|---|---|---|---|---|---|
| S1 | Haldia Panamax wait vs lighterage | Tide and lighterage engines; stochastic integration only bounded | 7.8 m scenario condition | Cargo basis, vessel hydrostatics, transfer particulars/cost, laycan, tariffs | SYNTHETIC TEST ONLY |
| S2 | Large Haldia-region parcel; reject Haldia Capesize | Physical constraints, transfer framework | Haldia region/Capesize rejection | Cargo, origin, Dhamra berth/route, smaller-vessel costs | BLOCKED |
| S3 | Paradip berth compatibility | Berth/cargo compatibility | Coking coal compatibility requirement | Berth IDs/types, permission, laytime/demurrage | SYNTHETIC TEST ONLY |
| S4 | Oversize Visakhapatnam vessel | LOA/beam feasibility | Hard limit behavior | Candidate vessel, berth and limits | SYNTHETIC TEST ONLY |
| S5 | Paradip >5-day congestion at 15% | Scenario cost/expected demurrage framework | 15% stress condition | Complete distribution, remaining weights, dependence, tariff | BLOCKED |
| S6 | Q90 +30 spike vs falling Q50 | Frozen supported 30/60 forecasts | 30/60 model outputs | Current spot, exact route/laycan, congestion | SYNTHETIC TEST ONLY |
| S7 | Tight laycan forces booking now | Schedule propagation, infeasibility framework | Alternative/offset model | Exact laycan, ETA, route and rates | SYNTHETIC TEST ONLY |
| S8 | 40,000 t smaller-vessel economics | Candidate vessel cost framework | Approximate 40,000 t | Cargo basis, route, berth, class split/cost | BLOCKED |
| S9 | 3-day port closure | Congestion scenario framework | 3-day stress condition | Port, timing, probability, alternatives/cost | SYNTHETIC TEST ONLY |
| S10 | No feasible vessel/draft/LOA/laycan | All-infeasible deterministic/stochastic status | Expected infeasibility behavior | Complete candidate fixture and constraints | SYNTHETIC TEST ONLY |

Formal acceptance outcome remains NOT RUN for S1-S10. Synthetic fixtures may test code behavior only and must remain separate from operational configuration.

## Phase 8 execution

Synthetic fixture checksum:
`1c4b8f9366279d4efa152fc9d27679c3aa14a681882b969f82c3cc557c619109`

- Synthetic PASS: S1, S3, S4, S5, S6, S7, S8, S9, S10
- Synthetic BLOCKED: S2
- Synthetic FAIL: 0
- Formal acceptance NOT RUN: S1-S10
