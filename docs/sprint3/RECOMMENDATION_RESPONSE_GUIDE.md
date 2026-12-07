# Recommendation Response Guide

An optimal response means the solver proved the best objective among the
explicit generated candidate set. A feasible status is not a proof of global
optimality. Infeasible, unsupported and insufficient-data responses contain
no selected plan.

Synthetic classification is preserved separately from solver status.

The stochastic evidence file uses the same flat response envelope as the
deterministic example. Each `expected_*` cost component is probability-weighted
across the selected plan's scenarios. Sum the components **excluding**
`expected_total` (a subtotal, not an additional charge) to reconcile to
`expected_cost`.

Generated stochastic responses now optionally serialize selected scenario
weights and component costs as `scenario_costs`, making expected-cost and
demurrage reconciliation auditable without a separate solver trace.
