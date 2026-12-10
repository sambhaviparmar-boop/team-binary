# Sprint 3 Extended Deterministic Plan Selection

## Implemented subproblem

The Phase 5 implementation extends Phase 4's bounded one-cargo selector to
choose among complete, pre-evaluated direct, lighterage and two-leg
transshipment plans. Each plan is a supplied alternative with explicit legs,
physical/tide evaluations, transfer decisions where applicable, a complete
cost breakdown and matching cargo allocation.

For candidate plans `i`:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

`C_i` is the plan's explicit total cost in the request currency. Before model
construction, the selector rejects duplicate IDs, cargo mismatch, incomplete
delivery, plan or cost inconsistency, invalid source status/effective dates,
missing tide decisions, missing transfer information, and any non-feasible
leg or decision. One binary is created for each eligible complete plan and
the single exactly-one constraint selects one plan. Stable lexicographic
candidate-ID tie resolution is applied without perturbing the objective.

The SCIP selector does not create vessel, berth, tide-slot, route, transfer,
booking or cargo-allocation variables. It optimizes over the provided finite
plan list; tide slots and transfer modes are precomputed upstream. It is
therefore a deterministic complete-plan selector, not yet the full C1-C9
multi-cargo stochastic MILP described in
[MATHEMATICAL_FORMULATION.md](MATHEMATICAL_FORMULATION.md).

## Alternative evaluation

- **Direct:** one explicit leg; no transfer service.
- **Lighterage:** one mother-vessel leg plus one explicit lighter cargo leg;
  draft-limited retained quantity and transfer/loss quantities must reconcile.
- **Transshipment:** exactly two connected legs and one explicit hub service;
  cargo quantity must reconcile on both legs and the onward departure must
  follow unloading, transfer, storage and loading.

Required waiting and demurrage costs are separately computed for every
selected tide decision and combined with leg and transfer cost lines. Unknown
rates, contract rules, transfer capacity, or source validity exclude a plan;
they never become zero-cost defaults.

## Independent verification

`optimization/oracle.py::enumerate_transportation_plans` enumerates the
bounded supplied alternatives and independently checks source eligibility,
physical leg limits, tide timing and costs, mass conservation, transfer
capacity and scheduling, then calculates plan costs without calling the
solver's plan-validation helpers or the production cost calculator. The
comparison checks the eligible plan IDs, objective and selected optimal plan.
This only verifies the finite supplied alternatives and does not establish
truth of source data.

## Not included

Forecast quantiles, congestion scenarios, joint probabilities, booking
timing, multi-cargo assignment, route generation, continuous berth scheduling,
the full Action Plan C1-C9 MILP and B0/B1 comparison are not implemented.
Official S1-S10 cases remain unrun. Test rates, vessel records, tide windows,
routes and transfer services are synthetic and cannot support operational
decisions.
