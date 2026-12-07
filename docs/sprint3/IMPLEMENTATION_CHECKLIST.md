# Sprint 3 Implementation Checklist

The official source documents are readable. The Action Plan is draft v1.0,
dated 27 November 2026, and explicitly says to verify `[Verify]` values before
they are used. Exact source and page references are in
[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).

## Phase 2.5 — Requirements alignment and reference preparation

- [x] Read the 15-page Sprint 3 Action Plan PDF and the EPAM review Markdown.
- [x] Record deliverables, C1-C9, S1-S10, stochastic policy, baselines, gates,
  milestones and mentor recommendations with source references.
- [x] Reconcile the Plan's old Sprint 2 status with current verified evidence;
  document that Capesize-Haldia remains unsupported.
- [x] Audit all seven TOML templates; populate only sourced review/research or
  existing repository values with unit, provenance, verification status and
  explicit assumptions.
- [x] Keep actual dated tide windows, missing vessel properties, Dhamra berth,
  commercial tariffs and unspecified scenario inputs missing.
- [x] Record quantile point weights `0.3/0.4/0.3`, verify they sum to `1.0`,
  and leave congestion weights/dependence blocked.
- [x] Revise provisional migration 004 additively to represent transfer
  services, action-plan vessel fields, tide slots, baselines, output evidence
  and provenance.
- [x] Execute complete Sprint 1 sequence plus revised migration twice on a
  fresh disposable TimescaleDB; do not connect to port 55433.
- [x] Run configuration/SQL regression tests after edits.
- [x] Run `pip check`, the full Sprint 3 pytest suite and the Sprint 2 forecast
  verifier; record actual results in the completion report.
- [x] Confirm verified DB row/scenario counts and Sprint 3 table absence; no
  tracked Sprint 1/2 forecast or notebook files were changed.

## Phase 3 — Vessel and port constraint modelling

- [x] Add typed cargo, vessel, port, berth, tide, transfer, cost, congestion,
  optimization-input and feasibility-result models with unit/provenance
  validation.
- [x] Implement capacity, loaded-draft, draft-limited-intake, excess-cargo and
  measured-moisture WMT/DMT calculations; preserve fail-closed missing fields.
- [x] Evaluate direct vessel/port/berth/tide candidates for capacity, draft,
  LOA, beam, applicable DWT, commodity, berth type, source eligibility and
  effective dates.
- [x] Add read-only TOML loading and separate development/operational modes;
  operational mode requires verified and effective-dated evidence.
- [x] Add isolated synthetic test fixtures for four vessel classes and
  Haldia, Paradip, Visakhapatnam and Dhamra; all fixture values are test-only.
- [x] Add schema, intake, constraints, loader and candidate-enumeration tests.
- [x] Run full Sprint 3 tests, dependency check, read-only DB validator and
  Sprint 2 forecast verifier; results are in
  [PHASE3_COMPLETION_REPORT.md](../../reports/sprint3/PHASE3_COMPLETION_REPORT.md).
- [x] Add a synthetic feasibility CLI and Phase 3 model/unit documentation.
- [ ] Keep all S1-S10 solver acceptance cases unrun; do not claim operational
  feasibility or savings.

## Phase 4 — Deterministic direct-shipping MILP

- [x] Add validated candidate cost inputs and line-level breakdowns with
  explicit currency/rate units, WMT/DMT conversion, missing-vs-zero handling,
  and freight-included bunker/vessel-hire treatment.
- [x] Add a one-cargo direct-plan SCIP model with one binary per eligible
  candidate and exactly-one selection; preserve backend statuses and
  infeasible/insufficient/unsupported candidate diagnostics.
- [x] Re-evaluate candidate physical feasibility and source eligibility before
  solving; prohibit synthetic or research records in operational mode.
- [x] Expose equivalent optima and use a documented stable candidate-ID tie
  rule without perturbing the objective.
- [x] Implement a separate brute-force oracle that independently re-evaluates
  physical limits and direct cost; compare feasible IDs, objective and
  selection.
- [x] Add bounded synthetic tests, including fixed-seed solver/oracle
  comparisons, missing-data and status cases.
- [x] Add JSON CLI demonstration:
  `.venv/bin/python -m validation.sprint3.deterministic_demo`.
- [x] Document the direct cost model, MILP subset and oracle boundary.
- [x] Keep stochastic forecast/congestion costs, booking timing, ETA/laycan,
  tide-slot choice, transfer modes, baselines and official S1-S10 outside
  Phase 4.
- [x] Do not claim operational readiness, savings, or S1-S10 acceptance.

## Phase 5 — Tide, lighterage and transshipment

- [x] Add timezone-aware evaluation of explicit tide windows, allowable-draft
  semantics, transit fit, waiting, handling and delivery deadline.
- [x] Calculate waiting and demurrage separately using explicit laytime,
  counted time, waiting-count policy, rates, units and provenance; missing
  terms block a complete cost.
- [x] Require a matching tide decision for each tide-restricted leg and
  validate its estimated arrival against the leg's explicit arrival time.
- [x] Evaluate one complete lighterage alternative with draft-limited mother
  intake, explicit onward lighter leg, service capacity/throughput/loss,
  schedule, costs and provenance.
- [x] Evaluate a two-leg, one-hub transshipment alternative; check route,
  quantity, service, transfer duration, storage, onward departure timing,
  costs and provenance.
- [x] Extend deterministic SCIP selection to complete direct, lighterage and
  transshipment plans without replacing the Phase 4 direct interface.
- [x] Extend the independent exhaustive oracle to recalculate tide schedule,
  transfer timing, physical feasibility, cargo conservation and costs.
- [x] Add synthetic fixtures, focused tests and JSON demonstration; keep
  synthetic inputs isolated and label them as development evidence.
- [x] Run all Sprint 3 tests, dependency check, Sprint 2 forecast verifier,
  direct demo and transfer demo; record actual results in
  [PHASE5_COMPLETION_REPORT.md](../../reports/sprint3/PHASE5_COMPLETION_REPORT.md).
- [x] Keep forecast/stochastic integration, booking timing, route ETA/laycan,
  baseline comparison and S1-S10 acceptance outside Phase 5.
- [x] Do not claim operational readiness or commercial savings.

## Phase 6 — Frozen forecast integration

- [x] Reuse `ForecastInference` and explicitly load
  `quantile_models_capesize.joblib`; do not load or retrain a replacement.
- [x] Support explicit read-only database and checksummed-CSV observation
  sources; preserve source selection in forecast provenance.
- [x] Add typed `ForecastDistribution` and exact 12-tuple support matrix.
- [x] Enforce horizons 30/60, point-in-time `predict_history`, target dates,
  positive ordered calibrated quantiles and stale/missing-history statuses.
- [x] Reject Capesize-Haldia, Dhamra, unknown tuple, unsupported commodity,
  unsupported vessel and unsupported horizon requests.
- [x] Use Q50 as the deterministic USD/DMT freight rate and require explicit
  moisture for WMT-to-DMT conversion.
- [x] Preserve non-freight costs and expose Q10/Q50/Q90 illustrative totals.
- [x] Expose forecast-backed shipping-leg and direct-candidate cost helpers.
- [x] Add independent forecast cost arithmetic verification.
- [x] Add forecast adapter, contract, cost and informed-solver tests.
- [x] Add synthetic historical JSON forecast optimization demonstration.
- [ ] Run the final complete suite, forecast verifier and all demonstration
  commands; mark report evidence only after execution.
- [ ] Keep weighted stochastic optimization and booking choice outside scope.
- [ ] Do not mark S1-S10 passed or claim operational readiness.

## Gate 0 — Approved requirements and scope

- [x] Source documents are present and readable.
- [ ] Obtain confirmation that draft Action Plan v1.0 is the approved baseline.
- [ ] Resolve the Plan's migration-name mismatch (`005_sprint3_schema.sql`)
  against the repository's existing migration sequence through 003.
- [ ] Confirm the stale Plan statements about missing Sprint 2 inference,
  eight scenarios and units against the current frozen model and contract.
- [ ] Confirm the stated no-Capesize-Haldia constraint and any explicit
  Capesize proxy policy without changing the frozen model.
- [ ] Keep Sprint 1/2 notebooks, assertions, ingestion and forecast behavior
  untouched.

## Gate 1 — Source data readiness (blocking for operational decisions)

- [ ] Primary-source, current vessel particulars: usable capacity, DWT,
  light/laden draft or hydrostatics/TPC, LOA, beam, speed and fuel use.
- [ ] Current/effective port and berth allowable draft, beam, LOA, channel/UKC,
  availability and commodity/berth compatibility for selected scenarios.
- [ ] Add sourced Dhamra identity/berth data only after approval; source
  Sandheads transfer location, lighter capacity, weather limits and tariff.
- [ ] Obtain at least six effective-dated Haldia/Sandheads spring/neap tide
  slots with current allowable drafts and source references.
- [ ] Replace or clearly retain warnings for proxy sailing distances on
  scenario lanes.
- [ ] Obtain port-specific handling, laytime, demurrage, waiting, bunker,
  lighterage and transshipment rates/terms, currency and units.
- [ ] Establish measured cargo moisture and basis for WMT-to-DMT conversion.
- [ ] Complete congestion distributions with probabilities summing to one;
  approve freight/congestion dependence policy.
- [ ] Resolve missing S1-S10 quantity, unit, route, candidate and time inputs
  from an approved source; do not invent them.

## Gate 2 — Input and forecast contracts

- [x] Add source-aware, read-only TOML loader for vessel/port/tide references;
  no writes to the verified database.
- [ ] Add a DB-backed as-of snapshot loader after database migration approval.
- [ ] Reject partially verified, expired, missing or conflicting hard
  physical constraints for operational feasibility.
- [ ] Implement frozen forecast adapter for exact 12 supported tuples and only
  30/60-day horizons; retain `USD/DMT` and synthetic provenance.
- [ ] Explicitly reject Capesize-Haldia and every untrained tuple.
- [ ] Supply an approved current rate for `book now`; current rate is not
  implied by a future-horizon quantile.
- [ ] Preserve model/calibration/feature digests, cutoff, target date and
  input provenance; do not retrain/recalibrate the frozen bundle.
- [ ] Implement approved scenario policy; require complete joint weights and
  label three-point expected cost as an approximation.

## Gate 3 — Vessel, port, tide and transfer constraint model

- [ ] Peer-review MILP notation and C1-C9 before model implementation.
- [ ] Implement vessel intake from verified hydrostatics/TPC or an explicitly
  approved, bounded approximation.
- [ ] Enforce capacity, draft, LOA, beam, berth type/commodity, tide slot,
  waiting, laycan, transfer capacity/throughput/loss and source freshness.
- [ ] Include direct, Sandheads lighterage and Dhamra transshipment only when
  their services are source-backed.
- [ ] Return explicit blocked/infeasible reason; never relax missing limits.
- [ ] Keep all draft, tide and cost parameters source-tagged and effective-dated.

## Gate 4 — Full stochastic MILP, oracle and baselines

- [x] Add the bounded deterministic direct-shipping SCIP subset with explicit
  statuses and objective decomposition (Phase 4).
- [ ] Extend the model to the complete multi-parcel stochastic objective and
  all C1-C9 constraints.
- [ ] Include freight, lighterage/bunkering, voyage, port/handling, waiting
  and scenario-weighted demurrage on compatible units/currency.
- [x] Implement independent brute-force comparison for bounded deterministic
  direct plans.
- [x] Extend the independent oracle and returned-plan checker to deterministic
  transfer and tide decisions (Phase 5).
- [ ] Extend independent checking to stochastic, booking and laycan decisions.
- [ ] Add property tests: more allowable draft never increases lighterage;
  higher demurrage never lowers total cost.
- [ ] Implement exact S1-S10 cases once required inputs are approved; compare
  each bounded case with the oracle.
- [ ] Freeze B0/B1 definitions before reviewing results (Plan Day 10).
- [ ] Compare same inputs and synthetic as-of dates; report mean/median cost
  per tonne, total cost, demurrage, share cheaper and spread.
- [ ] Label all savings/replay output `indicative - synthetic freight data`;
  make no 10-15% savings claim unless results support it.
- [ ] Meet `<10 s` scenario solve goal and document hardware/version.

## Gate 5 — Explainability and handover

- [ ] Version and validate JSON request/response contract.
- [ ] Include selected plan, cost breakdown, quantiles, source tags, units,
  assumptions, binding constraints, excluded candidates and runner-up cost gap.
- [ ] Include model, calibration, solver, Git and input-snapshot provenance.
- [ ] Add one-command clean rebuild, solver logs, test evidence and acceptance
  report.
- [ ] Preserve limitations: synthetic rates, proxy distances, simplified
  intake, sparse scenarios, 30/60 horizons and no real-market validation.
- [ ] Handover stable interface to Sprint 4; do not implement dashboard here.

## Ten Action Plan acceptance cases

| ID | Source-defined behavior | Input completeness | Solver/oracle status |
|---|---|---|---|
| S1 | Compare 7.8 m neap-tide lighterage vs spring-tide wait; never direct full-laden Panamax. | Missing quantity, vessel hydrostatics, tide schedule, transfer/cost/laycan. | Not run |
| S2 | Reject direct Capesize-Haldia; choose supported transshipment/deep-water plan or cheaper smaller class. | Missing quantity, route, Dhamra berth/service/cost and forecast mapping. | Not run |
| S3 | Coking coal only to compatible Paradip berth; distinguish demurrage. | Missing berth permissions, tariff/laytime and cargo/vessel details. | Not run |
| S4 | Exclude Visakhapatnam vessel over LOA/beam limit. | Missing vessel and selected berth limits. | Not run |
| S5 | Paradip >5-day congestion at 15%; price expected demurrage. | Remaining congestion distribution, dependence, tariff and alternatives missing. | Not run |
| S6 | Compare Q90 +30-day spike and falling Q50; calculate rate-fall probability/saving respecting laycan. | Route, current rate, laycan and joint scenario data missing. | Not run |
| S7 | Tight laycan makes wait infeasible; book now and flag forgone savings. | Actual laycan, ETA, route and current rate missing. | Not run |
| S8 | About 40,000 tonnes; smaller Supramax/Handymax expected to beat larger classes. | Commodity, route, WMT/DMT, vessel capacities and cost schedules missing. | Not run |
| S9 | Three-day Bay of Bengal closure; recompute plan and cost increase. | Exact port, probability, candidates and tariffs missing. | Not run |
| S10 | No vessel meets draft, LOA and laycan; return diagnostics, not crash/violation. | Numeric fixture absent. | Not run |

## Phase boundaries and current stop condition

Phases 1-5 are complete within their stated boundaries. The full stochastic
optimizer and all official S1-S10 cases remain incomplete. Phases 4-5 provide
synthetic deterministic complete-plan selection only; operational decisions
remain blocked by Gate 0 approval and Gate 1 source data.

## Phase 7 checklist

- [x] Typed stochastic, congestion, joint, booking and risk records
- [x] Three-point freight and congestion probability validation
- [x] Scenario-specific demurrage and weighted expected cost
- [x] Bounded SCIP complete-plan stochastic selector
- [x] Independent stochastic oracle
- [x] Synthetic end-to-end stochastic demo
- [ ] Approved operational joint/dependence and congestion distributions
- [ ] Current spot rates, laycan and effective port tariffs
- [ ] Official S1-S10 acceptance execution

## Phase 7.5 audit

- [x] Trace 24 stochastic test conditions
- [x] Correct forged-cost and positive-probability infeasibility gaps
- [x] Add booking schedule propagation and horizon validation
- [x] Validate supplied joint marginal probabilities
- [x] Add stochastic oracle component/expected-cost validation
- [x] Verify frozen model and calibration checksum linkage
- [ ] Execute official S1-S10 acceptance fixtures

## Phase 8 synthetic acceptance

- [x] Freeze isolated S1-S10 synthetic fixture catalog
- [x] Generate JSON/CSV/Markdown acceptance reports
- [x] Execute 9 representable synthetic scenarios
- [x] Preserve S2 as BLOCKED
- [x] Verify community CSV 771 rows / 257 per index
- [ ] Load community rows into verified DB, awaiting explicit approval
- [ ] Execute official operational S1-S10 acceptance

## Phase 9

- [x] B0/B1 typed baseline modules
- [x] Synthetic baseline comparison demo
- [x] Offline synthetic replay interface
- [x] Synthetic sensitivity interface
- [x] Baseline, replay, sensitivity and oracle tests
- [ ] Verified database replay
- [ ] Community market-index database ingestion
- [ ] Formal operational savings evidence

## Phase 10

- [x] Recommendation and explainability records
- [x] Solver-derived deterministic recommendation demo
- [x] Cost, constraint, runner-up and rejection explanations
- [x] Versioned JSON response contract
- [x] JSON Schema request/response/error examples
- [x] Phase 9 evidence reconciliation
- [ ] Forecast/risk fields for stochastic explainable demo
- [ ] Formal operational API readiness

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.
