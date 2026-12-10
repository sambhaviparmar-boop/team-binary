# Phase 7 Test Traceability

The 24 requested conditions map to the following implementation and test evidence.

| # | Condition | Existing/current test evidence | Status |
|---|---|---|---|
| 1 | Three-point weights | `test_scenario_generator.py::test_three_point_weights_expected_value_and_order` | PASS |
| 2 | Joint probabilities | `test_scenario_generator.py::test_invalid_and_zero_probability_joint_sets`; `test_supplied_joint_marginals_must_match` | PASS |
| 3 | Invalid weights | scenario-generator tests; congestion/weight validation | PASS |
| 4 | Zero-probability scenarios | configuration and joint weight validation; solver ignores zero-probability infeasibility | PASS |
| 5 | Missing congestion | `test_congestion_model.py`; `test_config.py::test_single_congestion_stress_input...` | PASS |
| 6 | Scenario demurrage | `test_stochastic_costs.py::test_demurrage_scenario_is_calculated_at_scenario_time` | PASS |
| 7 | Zero demurrage | same demurrage test at counted 8 / laytime 10 | PASS |
| 8 | Positive demurrage | same demurrage test at counted 12 / laytime 10 | PASS |
| 9 | Q50 differs from expected optimum | `test_stochastic_solver.py::test_q50_candidate_differs_from_expected_cost_optimum` | PASS |
| 10 | Booking now optimum | deterministic booking/data model; stochastic now requires explicit spot rate | PARTIAL |
| 11 | 30-day optimum | supported forecast and horizon test; no synthetic end-to-end optimality fixture selecting 30 | PARTIAL |
| 12 | 60-day optimum | stochastic demo selects 60-day synthetic alternative; oracle agrees | PASS synthetic |
| 13 | Future deadline violation | `test_booking_optimizer.py::test_future_delivery_deadline_rejects_delayed_booking` | PASS |
| 14 | Booking delay invalidates tide | tide tests plus schedule propagation reject loading outside laycan; direct stochastic tide coupling remains supplied-plan only | PARTIAL |
| 15 | Waiting vs lighterage under uncertainty | tide and lighterage tests exist separately; no stochastic joint wait/lighterage fixture | PARTIAL |
| 16 | Transshipment multiple freight sources | transshipment cost tests exist; no stochastic multi-source leg fixture | PARTIAL |
| 17 | Unsupported onward forecast | adapter reject tests exist, but no stochastic leg-specific onward-leg test | PARTIAL |
| 18 | Missing spot | `test_booking_optimizer.py::test_booking_now_requires_spot_and_future_requires_supported_forecast` | PASS |
| 19 | Equal expected costs | `test_stochastic_solver.py::test_stochastic_solver_ties_and_nonanticipativity` | PASS |
| 20 | All infeasible | stochastic positive-probability infeasibility test; deterministic all-infeasible test | PASS |
| 21 | Nonanticipativity | `test_stochastic_solver.py::test_stochastic_solver_ties_and_nonanticipativity` | PASS |
| 22 | Forged costs detected | stochastic oracle and solver forged-cost tests | PASS |
| 23 | Missing moisture | `test_deterministic_costs.py`; `test_forecast_cost_integration.py`; vessel-intake tests | PASS |
| 24 | Operational synthetic rejection | stochastic and deterministic operational-mode tests | PASS |

The partial conditions are genuine implementation boundaries or missing stochastic cross-coverage, not missing deterministic functionality.
