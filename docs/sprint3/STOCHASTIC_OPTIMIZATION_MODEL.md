# Stochastic Optimization Model

Phase 7 adds a bounded complete-plan stochastic selector. It is not the full
Action Plan multi-cargo MILP.

For eligible complete candidate plan `i`, the objective is
`sum_s P_s * C_i,s`. Exactly one binary candidate is selected:
`sum_i x_i = 1`, `x_i in {0,1}`. A selected plan is first-stage and is not
allowed to change vessel or mode after observing a scenario.

The implementation enumerates supplied complete plans and their booking
alternatives. It does not generate routes or continuous berth schedules.
Scenario infeasibility is retained and excluded; development-only deadline
policy must be explicit in the result.
