# Sprint 3 Deterministic Direct-Shipping MILP

## Implemented phase boundary

Phase 4 implements a bounded single-cargo, direct-shipping plan selector using
OR-Tools MPSolver with SCIP. It is not the complete Action Plan model: no
stochastic freight/congestion scenarios, booking-time choice, laycan/ETA
calculation, tide-slot optimization, lighterage/transshipment, baseline replay,
or S1-S10 acceptance execution is included.

Primary implementation:

- [`optimization/solver.py`](../../optimization/solver.py)
- [`optimization/cost_calculator.py`](../../optimization/cost_calculator.py)
- typed records in [`optimization/schemas.py`](../../optimization/schemas.py)
- independent exhaustive checker in [`optimization/oracle.py`](../../optimization/oracle.py)

## Decision model

Let `i` be one supplied direct vessel-port-berth-tide candidate with
independently recalculated deterministic cost `C_i`.

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

The exactly-one equality is added only when at least one candidate has a
revalidated physically feasible plan and complete cost schedule. The solver
creates exactly one binary variable per such candidate. Physical
infeasibility, unsupported source data, and missing cost data are retained as
rejected options with reasons; they are not assigned a fake objective value.
If no candidate can be selected, the result distinguishes infeasible,
insufficient-data, unsupported, invalid-input and solver-unavailable states.

Before model creation, the implementation reruns the Phase 3 direct physical
evaluator against the request date and source records. Operational mode
requires verified, effective-dated vessel, port, berth, tide (if used), and
cost records. Development mode accepts only verified or clearly synthetic
records. The optimization result carries feasible candidate IDs, rejected
candidates, selected plan, line-level cost, solver version, bound, gap,
candidate counts, and diagnostics.

## Objective costs and units

The objective consumes only explicit direct cost lines. Freight must be
`<currency>/DMT`; port/call and daily/tonne charges retain their declared unit.
WMT-to-DMT conversion requires supplied moisture. The model performs no FX
conversion. Freight-included bunker/vessel-hire/other items are shown as
included with zero incremental cost to prevent double counting.

The objective value is deterministic for the supplied cost schedule. It is not
an expected value derived from Q10/Q50/Q90 and is not a forecast of market
prices. Quantile scenario weights are intentionally not consumed in this
phase.

## Status, ties, and diagnostics

SCIP's statuses are preserved; an incumbent without an optimality certificate
is reported as `FEASIBLE`, not `OPTIMAL`. Equivalent candidates within the
configured numerical tolerance are exposed. A lexicographic candidate-ID
rule picks a stable representative among equivalent optima without changing
the cost objective. The exact selected candidate remains an actual optimum
within that tolerance.

The solver reports raw backend status, SCIP version, solve duration, model
variable/constraint counts, objective/best bound/gap where available, feasible
IDs, tie rule, and candidate rejection reasons. It does not claim optimality
on `NOT_SOLVED`, and does not substitute another backend if SCIP is absent.

## Inputs and outputs

`DeterministicOptimizationInput` carries one cargo request, candidate plans,
evaluation date, validation mode and currency. Each `CandidatePlan` includes
vessel/port/berth/tide records, source classification, physical feasibility
evidence, and candidate-specific `CandidateCostInput`. `prepare_direct_candidate_plans`
enumerates the physical combinations and attaches matching cost schedules.

The `OptimizationResult` and `OptimizationDecision` dataclasses are a typed
contract, not an HTTP API. The runnable JSON demonstration is:

```sh
.venv/bin/python -m validation.sprint3.deterministic_demo
```

It intentionally reads isolated synthetic fixtures, reports line costs and
maximum intake, shows a rejected beam-limit candidate, and verifies the result
with exhaustive enumeration. It declares that no official S1-S10 scenario
was run.

## Acceptance and test strategy

The Phase 4 tests cover cost conversion, missing-vs-zero rates, inclusion,
candidate filtering, exactly-one model structure, deterministic ties, solver
unavailability, operational rejection, physical revalidation, independent
oracle comparison, four vessel/port classes and fixed-seed bounded candidate
sets. These are synthetic implementation tests, not the ten official
acceptance scenarios. No operational readiness or commercial saving is
claimed.

## Dependencies and limits

Uses the already pinned OR-Tools SCIP package and standard-library dataclasses,
math, and date handling. No dependency manifest or database migration was
changed. Migration 004 is not applied. The model is limited to one indivisible
cargo and one direct option; split cargo, capacity allocation across multiple
parcels, lighterage, transshipment, stochastic expected cost and booking-time
tradeoffs remain future work.
