# FreightIQ Sprint 3 Phase 4 Completion Report

## Summary

Phase 4 implements a bounded deterministic direct-shipping selector for one
cargo request, transparent direct cost breakdowns, and an independent
brute-force oracle. The selector revalidates physical candidates, requires
complete explicit costs, creates one SCIP binary per eligible candidate, and
enforces exactly one selection.

The implementation and demonstration use only isolated synthetic fixtures and
synthetic cost schedules. This is development evidence, not operational
readiness, a booking recommendation, a savings claim, or approval of the draft
Action Plan. The complete stochastic model and official S1-S10 acceptance
scenarios remain out of scope or unrun.

## Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Explicit, validated direct candidate and result contracts | PASS | `optimization/schemas.py` includes cost input/breakdown, candidate plan, deterministic request, decision, status and diagnostics contracts. Finite values, units, currencies, moisture conversion and exactly-one result consistency are validated. |
| Deterministic direct cost decomposition | PASS | `optimization/cost_calculator.py` calculates freight, fixed port charge, handling, waiting, demurrage and supported optional direct charges with line-level provenance and units. |
| WMT/DMT conversions and freight unit | PASS | Freight is constrained to `USD/DMT`; WMT-to-DMT requires explicit moisture. Tests verify a hand-calculated 10,000 WMT at 10% moisture becomes 9,000 DMT. DMT-only cost can be calculated without inferring WMT. |
| Missing data versus explicit zero | PASS | Missing required rates/charges or billable quantities block a candidate; an explicitly supplied zero charge or zero days is accepted. |
| Avoid double-counting included costs | PASS | Bunker and vessel-hire inclusion must be explicit; included lines remain traceable but add zero. Other direct charges require an explicit inclusion flag. |
| SCIP direct MILP, one binary per eligible candidate | PASS | `optimization/solver.py` creates one binary per candidate with revalidated physical feasibility and complete costs, then applies `sum(x_i) = 1`. Model counts are returned. |
| Status mapping, tie handling and diagnostics | PASS | Result status distinguishes optimal, feasible, infeasible, insufficient data, unsupported, invalid input, not solved and solver unavailable. Equal optima use a documented lexicographic candidate-ID tie rule without changing the objective. Rejection reasons and bounds are surfaced. |
| Revalidate physical constraints before solving | PASS | Solver reevaluates vessel, port, berth, tide, provenance and effective-date constraints rather than trusting a supplied feasibility flag. Operational mode rejects synthetic records. |
| Independent exhaustive oracle | PASS | `optimization/oracle.py` independently recomputes physical limits and direct cost without calling the Phase 3 constraint evaluator or cost calculator. Solver/oracle compare feasible IDs, objective and selected optimum. |
| Synthetic tests for requested direct behaviors | PASS | New targeted Phase 4 tests cover conversion, missing/zero charges, inclusion, candidate selection, ties, rejection, unsupported/missing data, solver failure, forged-feasibility rejection, oracle comparison, fixed-seed cases and all four vessel classes. No official acceptance result is inferred. |
| Synthetic JSON CLI demonstration | PASS | `.venv/bin/python -m validation.sprint3.deterministic_demo` returned `OPTIMAL`, two eligible candidates, a beam-limit rejection, and an independently matching objective. |
| Sprint 3 regression suite | PASS | `.venv/bin/python -m pytest -v tests/sprint3`: **58 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Dependency consistency | PASS | `.venv/bin/python -m pip check`: `No broken requirements found.` No dependencies or manifest files were changed in Phase 4. |
| Sprint 2 forecast regression | PASS | `.venv/bin/python -m FreightForcasting.verify_capesize` passed: 8 foreign-key checks, Capesize import, 24 expanded and 480 legacy predictions; CSV/DB, target, chronological split and point-in-time checks matched. Frozen forecast behavior remains intact. This does not resolve the previously documented strict serialized-booster equality acceptance issue. |
| Migration 004 and verified database | PASS | No migration or database write was executed during Phase 4. The Sprint 2 forecast verifier ran as the requested read-only regression. Migration 004 was not applied to the verified database. |
| Frozen models and Sprint 1/2 notebooks | PASS | No model, notebook, ingestion, migration or original dependency files were edited in Phase 4. |
| Stochastic/booking/transfer/baseline model | NOT RUN | Deliberately excluded: no Q10/Q50/Q90 objective, joint congestion probabilities, booking-time choice, ETA/laycan, tide-slot optimization, lighterage/transshipment or B0/B1 comparison was added. |
| Official acceptance S1 | NOT RUN | Required scenario quantity, source-backed hydrostatics, tide schedule, transfer/cost terms and laycan remain incomplete. |
| Official acceptance S2 | NOT RUN | Required scenario quantity, route, Dhamra berth/service/cost data and supported forecast mapping remain incomplete. No Capesize-Haldia forecast was created. |
| Official acceptance S3 | NOT RUN | Source-backed berth permissions, cargo/vessel details, laytime and demurrage tariff remain incomplete. |
| Official acceptance S4 | NOT RUN | The synthetic beam-limit behavior is covered, but the official selected vessel and source-backed berth LOA/beam limits are missing. |
| Official acceptance S5 | NOT RUN | A single congestion stress condition is not a full distribution; dependency policy and demurrage/alternative costs remain incomplete. |
| Official acceptance S6 | NOT RUN | Route, current rate, laycan and joint forecast scenario inputs remain incomplete. |
| Official acceptance S7 | NOT RUN | Actual laycan, route/ETA and current rate are missing; booking-now tradeoff is not implemented. |
| Official acceptance S8 | NOT RUN | Exact commodity, route, weight/moisture basis, vessel capacities and cost schedules remain incomplete. |
| Official acceptance S9 | NOT RUN | Exact closure port, probability, candidate set and tariffs remain incomplete. |
| Official acceptance S10 | NOT RUN | Official numeric fixture is absent. Synthetic infeasibility behavior is tested but is not S10 acceptance. |
| Operational maritime optimization readiness | BLOCKED | No complete verified/effective-dated vessel, berth, allowable-draft, tide, cost or cargo-moisture dataset exists; draft Action Plan approval and official acceptance inputs are unresolved. |

## Demonstration evidence

The JSON demonstration used a synthetic cargo request of 10,000 WMT coking
coal at 8% moisture, corresponding to 9,200 DMT. It evaluated synthetic
Supramax, Panamax and Capesize options at a synthetic Paradip berth:

- SCIP version: `SCIP 10.0.0 [LP solver: SoPlex 8.0.0]`.
- Model: 2 eligible-candidate binary variables and 1 exactly-one constraint.
- Result: `OPTIMAL`; synthetic objective **USD 920,525**.
- Selected: synthetic Supramax candidate.
- Rejected: synthetic Capesize candidate, because the fixture's beam exceeds
  the synthetic berth limit.
- Independent oracle: matching feasible candidate set and objective; verified.
- The output explicitly reports `operational_recommendation: false` and an
  empty list of official acceptance scenarios executed.

These values are test inputs/results only and are not market prices or
operational dimensions.

During implementation, one focused cost test initially used an incorrect
hand-calculated expected subtotal. The line items were recomputed
independently (`900,000 + 500 + 18,000 + 20 + 20 = USD 918,540`), the
expectation was corrected, and the focused and complete test suites then
passed.

## Files added or updated

Implementation:

- `optimization/cost_calculator.py`
- `optimization/oracle.py`
- `optimization/schemas.py`
- `optimization/solver.py`
- `tests/sprint3/deterministic_fixtures.py`
- `tests/sprint3/test_deterministic_costs.py`
- `tests/sprint3/test_deterministic_solver.py`
- `validation/sprint3/deterministic_demo.py`

Documentation:

- `docs/sprint3/DETERMINISTIC_MILP.md`
- `docs/sprint3/DIRECT_COST_MODEL.md`
- `docs/sprint3/INDEPENDENT_ORACLE.md`
- Updated `docs/sprint3/MATHEMATICAL_FORMULATION.md`
- Updated `docs/sprint3/TECHNICAL_ARCHITECTURE.md`
- Updated `docs/sprint3/IMPLEMENTATION_CHECKLIST.md`
- Updated `docs/sprint3/DATA_GAP_ANALYSIS.md`

## Remaining limitations and handoff

This model selects a single indivisible direct option. It does not allocate
multiple cargo parcels across vessels, derive waiting/demurrage from laytime,
calculate ETA or sailing distance, choose tide slots, optimize transfer modes,
consume forecasts, or estimate stochastic expected cost. Current synthetic
inputs must remain isolated from operational configuration.

Phase 4 is complete for deterministic development modeling. Further
operational work remains blocked until the Action Plan is approved and
source-backed vessel/port/tide/cargo/cost data are supplied. S1-S10 remain
unexecuted and unpassed.
