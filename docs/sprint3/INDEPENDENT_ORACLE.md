# Sprint 3 Independent Deterministic Oracles

## Purpose and independence boundary

[`optimization/oracle.py`](../../optimization/oracle.py) exhaustively checks
small direct-shipping instances and bounded complete transportation-plan
instances against SCIP. The direct oracle does not call
`optimization.constraints`, `optimization.cost_calculator`, solver candidate
preparation, or MILP objective/constraint helpers. It directly re-evaluates
source eligibility/effective dates, required physical fields, cargo unit
conversion, capacity, draft intake, berth LOA/beam/commodity/class/type, and
each cost line.

It shares typed input records so both implementations consume the same
declared request and evidence. This shared data contract is the only intended
common model layer; computations are independently implemented.

The transportation oracle independently re-evaluates source eligibility,
physical limits at every leg endpoint, tide-window schedule and waiting cost,
cargo mass conservation, transfer service eligibility/capacity/throughput,
transfer duration, onward departure timing, and complete-plan cost. It does
not call the production constraint evaluator, cost calculator, tide
evaluator, transfer evaluator, or solver plan-validation helpers. A required
tide decision must match the explicit leg arrival timestamp.

## Oracle results

`enumerate_direct_plans()` returns per-candidate:

- independent physical feasibility classification and reasons;
- line-by-line charge quantity, rate, unit and amount;
- candidate objective, if complete;
- complete feasible candidate IDs, global objective and all equivalent
  optimum IDs.

`verify_milp_result()` compares the exact feasible candidate set, optimal
status/objective, and selected candidate membership in the oracle's optimum
set. A mismatch produces structured diagnostics and `verified = false`; the
demo raises an explicit failure instead of printing success.

`enumerate_transportation_plans()` returns independent per-plan status,
reasons, line costs, feasible IDs, global objective and equivalent optimum
IDs. `verify_transportation_result()` compares eligible IDs, status,
objective and selection with the SCIP result.

## Numerical policy

Objective and tie comparisons use explicit relative and absolute tolerances
(default `1e-9` and `1e-7`). The oracle enumerates the bounded candidate list;
it is not intended for large production spaces. It treats an incomplete cost
or unsupported physical record as blocked, never as a zero-cost candidate.

## Test evidence and limitations

Tests compare SCIP with the oracles on hand-authored synthetic choices and
fixed-seed bounded candidate sets, include physically infeasible candidates,
verify ties and forged cost/feasibility detection, and cover tide and transfer
schedule constraints. These tests are regression evidence for the supplied
candidate-selection subproblems only.

The oracle cannot verify source truth, frozen-model forecasts, route-derived
ETA, tide predictions, weather/navigation, SQL persistence, stochastic
scenario weights, baselines, or official S1-S10 cases. It verifies internal
consistency and independently recomputes results from provided input records;
synthetic fixtures cannot establish operational validity.
