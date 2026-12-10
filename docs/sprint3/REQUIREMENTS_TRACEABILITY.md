# Sprint 3 Requirements Traceability

## Readability and source status

Both requested references were opened and read locally:

- [FreightIQ_Sprint3_Action_Plan.pdf](references/FreightIQ_Sprint3_Action_Plan.pdf) — PDF 1.4, 15 pages, draft v1.0 dated 27 November 2026; its cover says it is for team and mentor review.
- [02_Team_Binary_FreightIQ_Review.md](references/02_Team_Binary_FreightIQ_Review.md) — readable Markdown with numbered sections and subsections.

The Action Plan says every value marked `[Verify]` must be confirmed against a primary source before it is used in a result shown to mentors (p. 2). The document is treated as the requested requirements source, but its own draft label means final approval is not evidenced by the PDF itself.

## Sprint 3 objective and deliverables

| Requirement | Source and location | Trace / status |
|---|---|---|
| Build a physical-constraint maritime optimizer taking commodity, tonnes and laycan plus a Sprint 2 probabilistic freight forecast; return the cheapest feasible vessel class, port, handling mode, and book-now/wait choice while respecting draft, LOA, beam and tide and pricing expected demurrage. | Action Plan §1.1, p. 2 | Target design; cannot claim operational feasibility until source data gaps close. |
| Deliver a mathematical optimization solver matching cargo volume to the optimal vessel class and port. | Action Plan §1.2, p. 2; EPAM review §4 Sprint 3 row | Solver deliverable. |
| Correctly select Capesize vs Panamax vs lighterage across ten challenging scenarios and enforce draft/LOA. | Action Plan §1.2, p. 2; EPAM review §4 | Ten source-defined cases transcribed in `config/sprint3/acceptance_scenarios.toml`; numerical results are not present in the source and remain unrun. |
| Use OR-Tools MPSolver (`pywraplp`) with SCIP; continuous costs make MPSolver a better fit than CP-SAT, with CP-SAT documented as an alternative. | Action Plan §1.3, p. 2 | Existing environment has SCIP; this phase does not build the maritime model. |
| Add a brute-force oracle independent of the MILP implementation and compare every test; disagreement is a defect. | Action Plan §1.3, p. 3; §§6.1, 7 OP-1/OP-3/VL-2, pp. 7, 9-10 | Required for Phase 3+; not implemented here. |
| Return an explainable plan, cost breakdown, binding constraints and runner-up option/cost gap. | Action Plan §1.3, p. 3; §7 OP-8, p. 10 | Contract requirement; no solver result exists yet. |
| Tag every parameter as verified, review-value, assumed or synthetic; label results using synthetic freight indicative and do not present savings as real. | Action Plan §1.3, p. 3; §12.1, p. 13 | Reflected in TOML provenance fields and gaps; no savings result produced. |
| Prepare a stable Sprint 4 JSON contract and store runs/results with traceable inputs. | Action Plan §§6.1-6.2 and 12.2, pp. 7, 13; §13.1, p. 14 | Existing schema is revised to carry outputs and audit fields; API implementation remains future work. |

## Mathematical and operational requirements

| Requirement | Source and location | Required interpretation |
|---|---|---|
| MILP objective: ocean freight + lighterage/bunkering + expected demurrage penalty. | Action Plan §1.2, p. 2; §6.4, p. 8; EPAM review §3B | Action Plan also lists voyage/bunker, port dues and waiting cost. See [MATHEMATICAL_FORMULATION.md](MATHEMATICAL_FORMULATION.md). |
| Decision dimensions: cargo parcels, vessel options/classes, discharge ports, direct/lighterage/transshipment modes, tide/time slots, stochastic scenarios, and booking time now/+30/+60 days. | Action Plan §6.4, p. 8 | Model candidate tuples only after sourced compatibility checks. Forecast horizons remain 30/60 days; booking-now input needs a supported current rate. |
| Assignment: every parcel assigned once to a vessel/port/mode/booking time, with explicit unserved slack rather than silently dropping infeasible cargo. | Action Plan §6.4 C1, p. 8 | Infeasibility must be returned explicitly. |
| Draft/intake: direct cargo quantity cannot exceed the vessel's cargo intake at allowable draft; lighterage amount covers the shortfall and is bounded by lighter capacity. | Action Plan §6.4 C2-C3 and intake formula, p. 8 | Linear draft model is explicitly a simplification; vessel hydrostatics/TPC is preferred future evidence. |
| LOA and beam are hard berth limits; impossible combinations are excluded and auditable. | Action Plan §6.4 C4, p. 8; EPAM review §3B | Never select an oversized vessel because of a cheaper rate. |
| Tide-slot choice determines waiting; arrival/ETA plus waiting must fall within laycan. | Action Plan §6.4 C5-C6, p. 8; §6.5, p. 9 | Requires valid slot, sailing distance/speed and date bounds. |
| Expected demurrage is linearized with nonnegative excess laytime `e >= wait + waiting + discharge - laytime`; minimizing the penalty makes it equal the positive overrun. | Action Plan §6.4 C7, p. 9; Appendix B Q2, p. 15 | Requires sourced laytime and demurrage terms and scenario waits. |
| Commodity must be compatible with berth type, including mechanized/manual coal-berth differences. | Action Plan §6.4 C8, p. 9 | Missing permission is not permission. |
| Transshipment is via a deep-water port (example Dhamra) with added coastal/barge cost and delay. | Action Plan §6.4 C9, p. 9; EPAM review §3B | Dhamra berth and transfer data are absent from the inspected repository; remain blocked. |
| Scenario infeasibility must return a reasoned result, not a crash or violating plan. | Action Plan §7 OP-9, p. 10; S10 §9, p. 12 | Must include binding/violated constraints where determinable. |
| Independent verification beyond the ten cases: monotonic draft/lighterage and demurrage/cost properties, randomized small-instance oracle checks, and independent feasibility re-check of each returned plan. | Action Plan §9, p. 12 | Future tests must be independent of MILP helper logic. |

## Vessel, port, tide and transfer requirements

| Requirement | Source and location | Evidence / limitation |
|---|---|---|
| Distinguish Capesize, Panamax, Supramax/Handymax and lighterage/barge options; include capacity, light/laden draft, LOA, beam, speed, fuel use, daily cost and source. | Action Plan §§6.2-6.3, pp. 7-8 | Class ranges are marked `[Verify]`; no individual vessel profile is supplied. |
| Capesize typical DWT 120,000-200,000 t and laden draft 16-18 m; Panamax 60,000-80,000 t and 12-14.5 m; combined Supramax/Handymax 35,000-60,000 t and 10-12.8 m. | Action Plan §6.3, pp. 7-8 | Review-stage class ranges only. The combined range is not split into separate class values. |
| Haldia is shallow/tidal with review draft around 7.5-8.5 m and LOA limits; compare Sandheads lighterage with Dhamra transshipment. | EPAM review §3B; Action Plan §§1.2, 6.3, 6.5, pp. 2, 7, 9 | Range is not a current berth/tide limit. S1's 7.8 m is a test condition only. |
| Paradip has mechanized/manual coal berth differences, review draft about 14.5 m, and demurrage schedules. | EPAM review §3B; Action Plan §§6.3, 7 DM-1/DM-4, pp. 7, 9-10 | Existing berth records are partially verified and conditional. |
| Verify Haldia, Paradip and Visakhapatnam limits; add Dhamra. Each berth needs sourced draft, LOA, beam and type. | Action Plan §3.2 and tasks DM-1/DM-6, pp. 4, 9-10 | Dhamra and beam values are missing. Current allowable draft and tide data are not equivalent to design draft/current depth. |
| Haldia/Sandheads tide model must include spring/neap slots; DM-6 calls for at least six slots. | Action Plan §§6.2, 6.5 and task DM-6, pp. 7, 9-10 | No dated tide table was found. The example `+0.7 m` spring increment is explicitly `[Verify]`, not a value to populate. |
| Waiting economics compare lighterage cost for shortfall against waiting/vessel daily cost and expected demurrage risk. | Action Plan §6.5, p. 9; EPAM review Socratic Q1 | Costs/tides are missing; break-even cannot yet be calculated. |
| Lighterage/transshipment require actual compatible capacity, transfer time/delay and cost; Sandheads is an anchorage and must not be invented as a port master record. | Action Plan §§6.2, 6.4 C2-C3/C9, pp. 7-9; EPAM review §3B | Transfer service data and Dhamra reference data remain absent. |

## Stochastic forecast coupling

| Requirement | Source and location | Status / caveat |
|---|---|---|
| Use Q10/Q50/Q90 as a three-point scenario approximation with weights 0.3/0.4/0.3, crossed with a small set of port-congestion scenarios. | Action Plan §§1.3, 5.1 and 6.6, pp. 3, 6, 9 | The three weights sum to 1.0. They are an explicit Swanson-type approximation, not probabilities inferred from quantile labels. |
| Include 2-3 port congestion scenarios (examples normal/moderate/severe); expected-cost weights for each port's complete distribution sum to one. | Action Plan §6.6, p. 9; task DM-4, p. 10 | No complete congestion values/probabilities are supplied. S5 alone specifies a >5-day Paradip condition with 15% weight. |
| Cross freight and congestion scenarios in a two-stage/scenario-based optimization and report expected demurrage. | Action Plan §§1.3, 6.1, 6.6, pp. 3, 7, 9; EPAM review §§2.3, 3A | The Plan does not specify whether freight and congestion are independent. Do not multiply marginal weights until a dependence/joint-weight policy is approved. |
| Distinguish the weighted discrete expected cost from an empirically/statistically established forecast mean; retain synthetic-data labels. | Action Plan §§1.3, 6.6, 10.2, pp. 3, 9, 12; EPAM review §3A | The discrete weighted rate is a model approximation only. It is not a calibrated predictive mean or real-market expectation. |
| For wait/book, report probability rate falls and expected saving, with additional delay/demurrage risk; horizons only 30/60 days. | Action Plan §6.6 and task OP-7, pp. 9-10; EPAM review §3A | Requires a current rate, supported forecast tuple, complete scenario policy and laycan. Do not extrapolate to other horizons. |
| Calibration caveat in the Action Plan: old Sprint 2 coverage values and suggested interval widening/±25% sensitivity. | Action Plan §§3.2, 6.6 and task CO-4, pp. 4, 9-10 | These values predate the current Capesize-inclusive frozen bundle. Current Sprint 2 evidence is authoritative for runtime; do not alter/retrain models in this phase. |

## Baseline and savings evidence

| Requirement | Source and location |
|---|---|
| Freeze baseline definition before viewing results (Day 10). | Action Plan §10, p. 12; schedule Day 10, p. 11 |
| B0 naive spot: book immediately at as-of rate with default Panamax and Paradip, no tide/lighterage optimization, pay realized demurrage. | Action Plan §10.1, p. 12 |
| B1 rule-of-thumb: largest class allowed by port draft, book immediately, lighter only if draft is violated. | Action Plan §10.1, p. 12 |
| Compare both baselines with FreightIQ MILP; run same synthetic as-of dates (example monthly 2022-2025) and S1-S10. | Action Plan §§10.1-10.2, p. 12 |
| Report average/median cost per tonne, total cost, demurrage cost, share of runs cheaper and spread; label every figure `indicative - synthetic freight data`. Do not claim 10-15% savings unless measured. | Action Plan §10.2, p. 12; EPAM review §5 Q3 |
| Real-data replay with CEA stocks/DGCIS imports is backlog work until real freight data is obtained. | Action Plan §§2, 10.2 and 13.3, pp. 3, 12, 14; EPAM review §3C |

## The ten acceptance scenarios

These are the Action Plan's exact IDs and business-logic expectations. Numeric
inputs are not supplied unless shown. The Plan says to verify port limits and
vessel specs before freezing the tests (§9, p. 11). The configuration records
source-defined behavior separately from solver/oracle numbers and all have
`execution_status = "not_run"`.

| ID | Source scenario | Source-defined pass behavior | Citation |
|---|---|---|---|
| S1 | Haldia, Panamax parcel, neap tide, allowable draft 7.8 m | Report shortfall tonnes, lighterage cost, waiting cost, choose the cheaper supported option and print break-even; no direct full-laden Panamax call. | Action Plan §9, p. 11; mechanics §6.5, p. 9 |
| S2 | Large coking-coal parcel (Capesize-scale) for Haldia region | Reject direct Capesize-Haldia; use transshipment/deep-water discharge with cost, or a smaller class if cheaper. | Action Plan §9, p. 11 |
| S3 | Paradip mechanized coal berth vs manual berth | Assign coking coal only to a compatible berth and distinguish expected demurrage by berth. | Action Plan §9, p. 12 |
| S4 | Visakhapatnam vessel above LOA/beam limit | Exclude oversized vessel even if cheaper and log the violated limit. | Action Plan §9, p. 12 |
| S5 | Paradip congestion above 5 days with 15% probability | Include expected demurrage; may shift port if supported congestion cost exceeds freight difference. | Action Plan §9, p. 12 |
| S6 | Q90 freight spike at +30 days vs falling Q50 | Output P(rate falls) and expected saving; book now or wait while respecting laycan. | Action Plan §9, p. 12 |
| S7 | Tight laycan, rates high | Waiting is infeasible; book now and flag savings forgone due to deadline. | Action Plan §9, p. 12 |
| S8 | Small parcel (about 40,000 t) | Smaller class (Supramax/Handymax) beats Panamax/Capesize after deadfreight and size economics. | Action Plan §9, p. 12 |
| S9 | Bay of Bengal cyclone: 3-day port closure | Treat closure as congestion stress, recompute plan and show cost increase against base case. | Action Plan §9, p. 12 |
| S10 | No vessel satisfies draft, LOA and laycan together | Return reasoned no-feasible-plan with constraints; never crash or return a violating plan. | Action Plan §9 and task OP-9, pp. 10, 12 |

Cargo sizes, most commodities/routes, candidate vessel particulars, many port
identities and all numerical outcome values are unspecified by the source.
They remain missing in TOML rather than being invented.

## Milestones, gates and acceptance criteria

| Milestone | Required outcome | Citation |
|---|---|---|
| Day 1-2 | Dependency/data checks and core learning; draft MILP, confirm Sprint 1/2 inputs. | Action Plan §8, pp. 10-11 |
| Day 3, Gate G1 | Peer-reviewed/signed-off MILP specification, schema and input contract; ready-check. | Action Plan §8, p. 11 |
| Day 6 | Deterministic constraint engine; sourced scenario distances/tide slots and vessel proxy work; 3 simple cases. | Action Plan §8, p. 11 |
| Day 7, Gate G2 | Constraint unit tests and oracle check; lighterage/transshipment begins. | Action Plan §8, p. 11 |
| Day 8 | Haldia Q1 answered numerically; stochastic layer starts; mentor review. | Action Plan §8, pp. 11-12 |
| Day 10, Gate G3 | End-to-end DB + forecast to JSON; baseline definition frozen before result review. | Action Plan §8 and §10, pp. 11-12 |
| Day 13, Gate G4 | 10/10 scenarios pass; baseline comparison documented. | Action Plan §8, p. 11 |
| Day 15 | Demo, acceptance report, reproducible evidence, defense and Sprint 4 backlog. | Action Plan §8 and §13, pp. 11, 14 |
| Sprint Definition of Done | All 10 tests pass and agree with oracle; draft/LOA/beam proven; forecast/warehouse integrated; every parameter sourced/tagged; baseline frozen and indicative; clean rebuild and limitations documented. | Action Plan §12.1, p. 13 |
| Performance and API handover | Each scenario under 10 seconds; stable JSON with plan, costs, risks, binding constraints, runner-up, source tags; fast what-if handover. | Action Plan §§7 VL-5/HO-1 and 13.1, pp. 10, 14 |

The Plan budgets 306 person-hours against approximately 330 hours (about 93%),
with cut order VL-5, VL-4, OP-7, then CO-4; it explicitly says not to cut
DM-1, OP-3 through OP-6, VL-1, VL-2 or VL-3 (§7, p. 10). If 15 days are
calendar days, it keeps gates and drops “Should” tasks (§8, p. 10).

## EPAM mentor recommendations

| Recommendation | Source | Sprint 3 response |
|---|---|---|
| Formalize data pipeline/provenance early because Baltic Exchange fixtures and commercial AIS feeds are paywalled; public reports/open AIS are proxies, not equivalent evidence. | EPAM review §2, “Proprietary Data Paywalls vs Public Proxies” | Keep source identity, data type and limitations attached; never promote proxy data to verified market truth. |
| Replace point forecasts with Q10/Q50/Q90 quantiles or Monte Carlo; supply risk/reward probability matrix. | EPAM review §3A | Scenario engine/reporting; values must retain synthetic provenance. Matrix UI is Sprint 4. |
| Couple forecast and optimization stochastically, balancing lower freight against congestion/demurrage. | EPAM review §2.3; Action Plan §2.3, pp. 3-4 | Weighted scenarios; dependence policy still missing. |
| Implement exact East Coast physical port limits; model Haldia tide locks and Sandheads lighterage vs Dhamra transshipment. | EPAM review §3B | Source-qualified draft/LOA/beam/tide/service inputs are mandatory; current data is incomplete. |
| MILP objective includes ocean freight, lighterage/bunkering and expected demurrage, constrained by draft/tide, beam and laycan. | EPAM review §3B | Formalized in [MATHEMATICAL_FORMULATION.md](MATHEMATICAL_FORMULATION.md). |
| Build five-year 2020-2025 market replay using CEA coal stocks, DGCIS import volumes and historical Baltic trends; compare demurrage/charter costs. | EPAM review §3C | Action Plan narrows Sprint 3 to synthetic 2021-2025 replay; real-data replay remains backlog. |
| Defend Haldia neap-tide 7.8 m wait-vs-lighterage choice and define a baseline for the 10-15% savings question. | EPAM review §5 Q1/Q3 | S1 and B0/B1; no numeric answer or savings claim before sourced inputs/results. |
| Acknowledge structural-break detection is absent and use regime events as stress scenarios, not as a claimed detector. | EPAM review §5 Q2; Action Plan §13.2, p. 14 | No drift detector is introduced in Sprint 3. |

The EPAM roadmap's cross-sprint acceptance context is: Sprint 1 warehouse with
3+ years of weekly indices and physical berth constraints; Sprint 2
30/60-day probabilistic forecasting, `<8%` 30-day MAPE and validated 80%
intervals; Sprint 3 ten challenging vessel/port scenarios with draft/LOA
enforced; Sprint 4 interactive what-if dashboard (EPAM review §4). The
current Sprint 2 evidence is synthetic and has a separate strict
serialization failure; do not treat the roadmap target as proof of
real-market validity.

## Cross-sprint reconciliation and blockers

The Action Plan's dependency inventory (§3.2, p. 4) describes Sprint 2 as
having no packaged model, only eight non-Capesize series, no inference API
and unresolved units. That snapshot is stale relative to the verified
workspace: the frozen model is available for 12 combinations at 30/60 days,
predicts positive ordered Q10/Q50/Q90 in `USD/DMT`, and includes four
synthetic Capesize scenarios for Paradip/Visakhapatnam. No Capesize-Haldia
combination exists. The Action Plan's proposed BCI/BPI Capesize proxy is not
implemented by that frozen model (BCI is outside its feature contract), and
must not be conflated with a forecast or used to fabricate Capesize-Haldia.
See [SPRINT3_READINESS_REPORT.md](../../verification_output/SPRINT3_READINESS_REPORT.md)
and [sprint3_forecast_contract.md](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md).

The Action Plan's listed historical coverage values and CO-4 recommendation
also predate the current bundle and its vessel-specific calibration. No
model change is authorized by this requirements-alignment phase. Sprint 2
strict serialized-booster equality remains failed; real-market validation
remains blocked.

Still blocking a real optimization decision: date-specific current allowable
draft/tide/UKC, current Dhamra port/berth, complete vessel hydrostatics and
usable capacities, beam limits, service capacity/costs, complete port
congestion distributions and joint dependence with freight, tariffs/laytime,
moisture basis when cargo is WMT, and complete scenario inputs. The
provisional SQL schema is revised but not applied to any database.

## Phase 7 traceability

PASS: typed bounded stochastic records; 0.30/0.40/0.30 freight approximation;
explicit independence/supplied-joint policy; scenario-specific demurrage;
booking alternatives; bounded SCIP complete-plan objective; independent
enumeration oracle; synthetic demo and automated tests.

BLOCKED: calibrated congestion distributions, approved joint dependence,
effective tariffs/laytime, current spot rates, laycan/ETA, operational
source provenance and S1-S10 acceptance inputs. NOT RUN: official
S1-S10 scenarios.

## Phase 7.5 audit status

- PASS: 24-condition coverage matrix created and missing stochastic adversarial cases added.
- PASS: forged-cost, probability, feasibility and oracle inconsistencies are detected.
- PASS: booking offset schedule propagation and horizon consistency are implemented.
- PASS: supplied-joint marginal validation is implemented.
- BLOCKED: approved operational congestion, joint dependence, spot, tariff and laycan data.
- NOT RUN: official S1-S10 acceptance scenarios.

## Phase 8 synthetic acceptance status

- PASS: 9 synthetic representable scenarios (S1, S3-S10).
- BLOCKED: S2 because Dhamra transfer data and supported forecasts are absent.
- FAIL: 0 synthetic acceptance fixtures.
- NOT RUN: official/formal operational S1-S10 acceptance.
- BLOCKED: disposable TimescaleDB ingestion testing because the Docker daemon is unavailable.
- BLOCKED: verified database ingestion pending explicit approval.

## Phase 10 traceability

- PASS: actual-solver recommendation serialization and independent oracle status.
- PASS: cost reconciliation, constraints, runner-up and rejected-candidate structures.
- PASS: NaN/Infinity rejection and null operational readiness gating.
- PASS: versioned JSON Schema validation for request and response examples.
- BLOCKED: stochastic forecast/risk demo fields are not populated by the deterministic explainability demo.
- BLOCKED: operational API readiness pending source, tariff and database verification.

## Sprint 3 dataset extension

| Requirement | Evidence | Result |
|---|---|---|
| Data receipt, validation, cleaning and derived research outputs | [Dataset validation](../../reports/sprint3/DATASET_VALIDATION_RESULTS.json) | PASS for research scope |
| Research/operational separation | Explicit development-only loader; tests under `tests/sprint3`; no changes to operational configuration or fixtures | PASS |
| Verified candidate particulars and contractual commercial inputs | [Updated gap analysis](DATA_GAP_ANALYSIS.md) | BLOCKED; no inferred operational parameters or lighterage tariffs |
| S2 and formal operational acceptance | [Acceptance results](../../reports/sprint3/scenario_acceptance.json) | S2 BLOCKED; formal S1–S10 NOT RUN |
| Database persistence | [Disposable staging test](../../reports/sprint3/regression_logs/disposable_staging.log) | Staging PASS in disposable instance; verified deployment BLOCKED pending approval |

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.
