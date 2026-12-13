# EPAM Mentor Demonstration Guide

Recommended sequence:

1. `deterministic_demo`: physical feasibility and complete-plan selection.
2. `transfer_optimization_demo`: tide/lighterage/transshipment evidence.
3. `forecast_optimization_demo`: supported historical frozen forecasts.
4. `stochastic_optimization_demo`: synthetic scenario weights and demurrage.
5. `run_acceptance_scenarios`: synthetic S1-S10 evidence.
6. `baseline_comparison_demo`: actual synthetic B0/B1/FreightIQ SCIP comparison.
7. `explainable_optimization_demo`: deterministic and stochastic JSON response.

## Technical answers

- MILP is used because candidate plans and exactly-one selection are bounded linear binary decisions.
- Forecasts feed candidate freight rates; they do not bypass physical constraints.
- Cheap freight can be infeasible due to draft, LOA, beam, DWT, tide or deadline constraints.
- Lighterage beats waiting only when complete sourced costs and timing establish the result.
- Freight/congestion uncertainty is combined only through approved joint probabilities.
- Demurrage is `max(0, counted time - laytime) * contractual rate` per scenario.
- Independent oracles independently recalculate candidate feasibility and objective arithmetic.
- Baseline savings require equal cargo, deadline, cost units and feasible comparable decisions.
- Structural freight-market changes require new verified replay/calibration evidence.
- Operational limitations include missing tariffs, laycan, congestion, spot rates and verified port data.

## Sprint 3 closure supplement

The [closure decision](../reports/SPRINT3_FINAL_REPORT.md#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](../reports/SPRINT3_FINAL_REPORT.md#cleanup-and-integrity) record
current statuses. Published [transfer charge components](../reports/SPRINT3_FINAL_REPORT.md#docs-sprint3-lighterage-model-md)
and [Dhamra design references](../reports/SPRINT3_FINAL_REPORT.md#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

Use the bounded wait-vs-lighterage comparison to demonstrate real candidate
rebuilding and oracle verification rather than the historical precomputed
S1 subtotal. The current synthetic comparison can prefer waiting; no
10–15% savings result or 10/10 pass is forced.
