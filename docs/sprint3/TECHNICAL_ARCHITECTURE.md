# Sprint 3 Technical Architecture

## Scope and requirements basis

Design an additive maritime cargo-allocation optimizer using OR-Tools
MPSolver/SCIP, a source-backed physical-constraint layer, the frozen Sprint 2
forecast, and an independent brute-force oracle. The Action Plan defines the
objective, C1-C9 constraints, S1-S10 acceptance logic, B0/B1 baselines, and
15-day gates. See [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).

The Action Plan PDF is draft v1.0 and requests primary-source verification
for `[Verify]` values. Phase 2.5 aligned requirements and recorded research
inputs. Phase 3 added typed domain records, read-only TOML reference loading,
simplified vessel-intake calculations, and deterministic physical feasibility
screening. Phase 4 added a bounded direct-shipping deterministic selector and
independent exhaustive checker. Phase 5 adds explicit tide-slot timing and
waiting/demurrage evaluation, lighterage and two-leg transshipment candidate
evaluation, complete-plan selection, and independent exhaustive verification.
All new maritime examples remain synthetic development evidence. No
operational source data is ingested, S1-S10 are not run, and Sprint 1/2
behavior is preserved.

## Proposed runtime flow

```text
Validated cargo + as-of request
  -> validate WMT/DMT, moisture basis, laycan and exact forecast tuple
  -> read-only, provenance-qualified snapshot of route/vessel/berth/tide/cost
  -> build physically eligible vessel/port/berth/mode/slot options
  -> frozen ForecastInference Q10/Q50/Q90 at supported 30/60-day horizons
  -> explicit freight/congestion scenario policy and complete joint weights
  -> OR-Tools MPSolver / SCIP MILP
  -> independent small-instance brute-force oracle + feasibility re-check
  -> explainable versioned JSON, cost/provenance, binding constraints,
     runner-up and cost gap
  -> persist run snapshot and results only after approved migration
```

Missing physical inputs, unsupported forecasts, missing tariffs, incomplete
scenario probabilities, unknown dependence, invalid unit conversion, an
infeasible model or solver failure must return explicit status and diagnostics.
Do not silently remove a hard constraint, select an unverified default, or
return a success-shaped zero cost.

## Model and policy boundaries

- **Solver:** `pywraplp` with SCIP, as selected in Action Plan §1.3. Keep the
  optimizer optional so forecast/ingestion paths do not import it unnecessarily.
- **Vessel/port:** sourced usable capacity, actual draft/LOA/beam and berth
  compatibility; DWT or typical class ranges alone are insufficient.
- **Tide/transfer:** date-specific allowable draft and windows; service-backed
  lighterage/transshipment with capacities, throughput, loss, delay and cost.
- **Objective:** the full model includes ocean freight,
  lighterage/bunkering, voyage/port/handling, waiting and expected demurrage,
  normalized to an approved currency and unit. Phase 4 implements only
  explicit deterministic direct charges for the one-cargo selector.
- **Forecast:** reuse `ForecastInference`; exact trained tuples only, horizons
  30/60, `USD/DMT`, synthetic labels and existing digests/provenance. No model
  training or modification. Capesize-Haldia remains unsupported.
- **Scenario weights:** the Action Plan specifies Q10/Q50/Q90 weights
  `0.3/0.4/0.3` (sum 1.0) as a discrete approximation. These are not inferred
  from quantile labels and do not establish the model's statistical mean.
  Congestion weights are incomplete; freight/congestion dependence is
  unspecified. Do not construct joint probabilities until approved.
- **Oracle:** enumerate bounded options independently of MILP helpers and
  independently recompute objective/physical feasibility.
- **Explainability:** chosen plan, full cost breakdown, forecasts, hard
  exclusions, binding constraints, runner-up/cost gap, assumptions, source
  tags and frozen-model/solver identities.

The linear draft/intake approximation and deterministic/stochastic details
are specified in [MATHEMATICAL_FORMULATION.md](MATHEMATICAL_FORMULATION.md).
The ten source-defined business outcomes are in `config/sprint3/acceptance_scenarios.toml`;
numeric fixtures remain incomplete and all are `not_run`.

## Components and contracts

| Component / file | Purpose; inputs -> outputs | Dependencies | Acceptance criteria | Testing strategy |
|---|---|---|---|---|
| Domain/config: `optimization/schemas.py`, `optimization/config.py`, `config/sprint3/*.toml` | Typed status/units/provenance; TOML evidence -> validated configuration or explicit error. | Python stdlib `tomllib`; existing types. | Reject template-only/empty runtime inputs; retain source, status, units, missing fields; do not treat research values as verified. | Parse all seven TOML files, validate required metadata, test missing fields/status failures and scenario weights. |
| Vessel intake: `optimization/vessel_intake.py` | Vessel condition/draft, capacity and data provenance -> supported intake or typed rejection. | Standard library; later source-backed vessel records. | No class defaults; enforce capacity and a single replaceable intake interface. | Hand-calculated boundaries and missing hydrostatics; compare supported method against independent calculation. |
| Read-only data: `optimization/data_loader.py` | As-of request -> source-qualified vessel, berth, tide, lane, cost and transfer snapshot. | Existing `ports`, `berths`, `trade_lanes`, `data_sources`; psycopg. | Stable read-only snapshot; stale/partial/unverified mandatory data is surfaced and blocks. | Mocked repository tests, disposable DB migration/integration checks, transaction/read-only assertions. |
| Forecast adapter: `optimization/forecast_adapter.py` | Supported point-in-time tuple -> frozen Q10/Q50/Q90 envelope. | `ForecastInference`, `freight_data.py`, `freight_features.py`. | Exact trained route/class/commodity and 30/60 horizon only; retain synthetic target/proxy label, `USD/DMT`, model/calibration/feature digest. Reject Capesize-Haldia. | Existing `FreightForcasting.verify_capesize`; adapter tests for unsupported tuples, horizon, provenance and future-feature rejection. |
| Physical constraints: `optimization/constraints.py`, `optimization/tide_optimizer.py` | Candidate vessel/berth/slot/mode -> eligibility, wait and explicit reasons. | Source-backed vessel, port, tide and service records. | Enforce capacity, draft, LOA, beam, commodity, laycan and transfer constraints; never relax missing limits. | Every constraint can bind; property tests; independent feasibility checker. |
| Cost/stochastic layer: `optimization/cost_calculator.py`, `optimization/scenario_generator.py`, `optimization/stochastic_solver.py` | Direct cost breakdown is implemented; weighted scenario costs remain future. | Standard library; future forecast adapter and approved joint weights. | Direct charges require explicit rate units, moisture for conversion, explicit inclusion of bunker/hire; stochastic costs require approved complete joint policy. | Hand-calculated direct cost and missing-vs-zero tests; future weight/dependence tests. |
| Transfer options: migration `transfer_options`; later loader/model | Lighterage/transshipment path, capacity, throughput, loss, delay and costs. | Existing canonical ports/berths and `data_sources`; approved tariffs. | Do not invent Dhamra/Sandheads operational data; transfer mode is eligible only with complete provenance and capacity/cost. | FK/check tests on disposable DB; validation of missing capacity/cost and mode/location. |
| Deterministic direct selector: `optimization/solver.py` | Typed one-cargo direct candidates -> minimum explicit direct cost or structured blocked/infeasible result. | OR-Tools 9.15.6755 / SCIP; existing physical constraint layer. | Revalidate physical feasibility; one binary per eligible candidate; exactly one selected; preserve rejection reasons and status. | Known-cost and tie tests, synthetic rejected candidates, status/error paths, and fixed-seed bounded cases. |
| Oracle: `optimization/oracle.py` | Small direct instance -> independently recomputed physical and cost results. | Python stdlib; shared typed records only. | Do not call Phase 3 constraints or direct-cost implementation; compare feasible set, objective and selected optimum. | Hand-authored cases, forged-feasibility test and fixed-seed candidates. |
| Baselines: future `validation/sprint3/baselines.py` | Same as-of/cost inputs -> B0/B1 and optimized comparison. | Solver, frozen baseline definitions and replay data. | Freeze definitions by Day 10; report required metrics and synthetic label; no unsupported 10-15% claim. | Identical cases/costs, regression of B0/B1 rule behavior, replay summaries. |
| Explain/API: `optimization/explainer.py`, `optimization/api_contract.py` | Run, cost, forecast and provenance -> stable versioned JSON. | Domain result models. | Include status, options/reasons, units, source tags, binding constraints and runner-up gap; no secrets or fake values. | Schema and deterministic serialization tests; unsupported/blocked outputs. |
| Database: `Data Collection/04_Database/sql/004_sprint3_optimization.sql` | Add vessel/port/tide/cost/transfer/scenario/forecast/run/result persistence. | PostgreSQL/TimescaleDB; canonical Sprint 1 tables. | Additive, provenance-aware, no copied port/berth/lane masters or seeded production values. | Complete 001 + route/berth seed + 003 sequence on a new disposable database; execute 004 twice; constraints/FKs and no seed rows. |
| Acceptance runner: `tests/sprint3/`, future `validation/sprint3/` | Execute S1-S10 and oracle/property checks; retain evidence. | pytest, SCIP, approved fixture data. | All ten pass, compare with oracle, one-command replay; no case is considered passed before execution. | Focused tests then full Sprint 3 suite; report actual results/status. |

## Schema and versioning

The repository migrations 001-003 exist; the next local migration is
`004_sprint3_optimization.sql`. The Action Plan calls its new file
`005_sprint3_schema.sql` (§6.2, p. 7), which conflicts with the actual
repository numbering. Keep the local sequence at 004 unless the repository
owners identify an omitted migration. Revised 004 remains provisional.

The new migration references canonical `data_sources`, `ports`, `berths` and
`trade_lanes`. It adds transfer service records because the original nine
tables lacked a typed way to capture lighterage/transshipment capacity,
location, delay, loss and scoped cost. Acceptance records can have no
probability; stochastic scenario weights are validated as complete sets by
application logic. Port/berth consistency and joint scenario-weight sums also
require application validation.

## Acceptance, baseline and runtime JSON

Action Plan §9 (pp. 11-12) defines S1-S10. Each configuration record includes
source-defined behavior, explicit unspecified fields and `execution_status =
"not_run"`. Do not replace missing values with fabricated fixtures. Before
solver acceptance, complete each scenario from approved, source-backed values.

B0 and B1 are defined in Action Plan §10.1 (p. 12); freeze baseline rules
before examining solver results. Use the same synthetic as-of dates and
S1-S10 cases, report mean/median cost per tonne, total cost, demurrage,
share-cheaper and spread. Label all results `indicative - synthetic freight
data`; real-data replay is not available.

The JSON response is intended to include:

- contract version, run ID and explicit status (`optimal`, `feasible_limit`,
  `infeasible`, `unsupported`, `blocked_data`, `invalid_request` or
  `solver_unavailable`);
- selected cargo/vessel/port/berth/slot/mode and booking offset, if feasible;
- original/normalized cargo quantity and units, forecast quantiles and
  synthetic labels, cost breakdown/currency/basis and scenario weights;
- binding constraints, excluded alternatives/reasons and runner-up cost gap;
- source references/tags/effective dates, data snapshot, model/calibration,
  solver and Git identities.

This is a future contract only; no Sprint 4 dashboard/API is implemented.

## Phase 3 implementation boundary

- `optimization.schemas` defines typed cargo, vessel, port/berth, tide,
  transfer, cost, congestion, request and feasibility result models. Partial
  reference records can be preserved for gap reporting, but explicit
  completeness methods and feasibility checks fail closed.
- `optimization.vessel_intake` computes remaining capacity, the Action Plan's
  linear draft approximation, intake shortfall and moisture-based WMT/DMT
  conversion. It never treats DWT as usable cargo capacity.
- `optimization.constraints` enumerates direct vessel/port/berth/tide
  candidates with structured physical checks and source/date diagnostics. It
  does not pick an optimal plan or infer a transfer service.
- `optimization.config` and `optimization.data_loader` load the existing TOML
  references without writing to the verified database. Synthetic test data is
  isolated under `tests/sprint3/fixtures/`; operational mode requires verified,
  effective-dated records.
- The Phase 3 data loader is TOML-backed. A DB-backed as-of repository adapter
  remains future work; migration 004 is still not applied to the verified DB.
- `validation.sprint3.feasibility_demo` demonstrates the evaluator using only
  synthetic fixtures and does not call the frozen forecast or cost layer.

The Phase 3 evaluator treats date-matched tide windows as candidate inputs.
Phase 4's direct selector remains a direct-only implementation. Phase 5
evaluates explicit tide windows and complete transfer alternatives but does
not derive sailing ETA, optimize booking offsets, or search for routes and
services. Restricted-draft direct calls are rejected with estimated
shortfall; the result does not imply that a real lighterage service is
available.

## Phase 4 deterministic implementation boundary

- `optimization.cost_calculator` computes a provenance-bearing direct cost
  breakdown from explicit freight, port, handling, waiting, demurrage and
  optional direct charges. It provides no production rates.
- `optimization.solver` rebuilds physical feasibility for every candidate,
  checks reference eligibility for the selected mode, recalculates costs and
  creates one SCIP binary per eligible option with a single exactly-one
  constraint. Missing cost data cannot become zero.
- `optimization.oracle` independently recomputes physical rules and cost
  lines, then compares the feasible ID set, objective and selected optimum.
- `validation.sprint3.deterministic_demo` emits JSON for a synthetic
  Paradip-only direct choice and requires an oracle match before success.
- The scope excludes split cargo, multiple parcel interactions, stochastic
  forecast/congestion scenarios, booking offset, ETA/laycan, tide-slot
  optimization, lighterage/transshipment, baseline comparison and S1-S10.
- Synthetic data is explicitly tagged and barred from operational validation.

## Phase 5 tide, transfer and complete-plan boundary

- `optimization.tide_optimizer` evaluates explicit arrival windows and
  source-qualified tide slots; verifies entry, transit, handling and delivery
  deadline; and computes separate explicit waiting and demurrage charges.
  Tide height is not treated as allowable draft, and UKC semantics must be
  explicit.
- `optimization.transfer_optimizer` evaluates one explicit lighterage
  operation or a two-leg, one-hub transshipment plan. It enforces service
  route/availability/effective date, capacity, throughput, commodity, cargo
  conservation/loss, timing, tide requirements and complete cost data.
- `optimization.solver.solve_transportation_candidates` selects one
  precomputed complete direct/lighterage/transshipment candidate. It does
  not create voyage, route, port, time-slot, transfer or cargo-allocation
  variables and is not the full Action Plan MILP.
- `optimization.oracle.enumerate_transportation_plans` independently
  re-evaluates the bounded candidate set, physical constraints, tide timing,
  transfer schedule, cargo conservation and costs before comparing the SCIP
  result.
- Synthetic evidence is in `tests/sprint3/transfer_fixtures.py` and
  `validation/sprint3/transfer_optimization_demo.py`; the demo does not
  access the verified database or frozen forecasts.
- Forecast quantiles, stochastic congestion, joint weights, booking choice,
  route-derived ETA/laycan, B0/B1 baselines, and official S1-S10 acceptance
  remain outside scope or unrun.

## Phase 6 frozen-forecast integration boundary

- `optimization.forecast_adapter` explicitly loads the frozen
  Capesize-inclusive bundle once and supports explicit database or
  checksummed-CSV observation sources. It uses existing `predict_history`
  point-in-time feature construction.
- `optimization.schemas.ForecastDistribution` preserves raw and calibrated
  quantiles, dates, horizon, model/calibration provenance, observation source
  and validation status.
- `optimization.cost_calculator` uses Q50 USD/DMT, converting WMT to DMT only
  with explicit moisture. It preserves all non-freight and leg/transfer cost
  components and exposes Q10/Q50/Q90 illustrative cost scenarios.
- Direct and multi-leg candidate preparation can replace only the freight
  charge with an exact supported forecast charge. Unsupported legs are
  rejected or require a separate provenance-labelled rate; there is no
  automatic vessel/route/commodity substitution.
- `optimization.oracle.verify_forecast_cost_arithmetic` independently
  recalculates DMT cargo, freight arithmetic and non-freight totals. It does
  not independently validate LightGBM statistical accuracy or calibration.
- `validation.sprint3.forecast_optimization_demo` demonstrates a 2025-09-01
  historical, synthetic forecast-informed direct selection. It is not a
  current market recommendation.
- Quantile weights, congestion, stochastic optimization, CVaR, booking
  timing and Sprint 4 work remain outside Phase 6.

## Current blockers and next phase

1. Draft Action Plan's approval and stale Sprint 2 dependency statements need
   owner confirmation.
2. No complete vessel hydrostatics/usable capacity, current allowable draft,
   tide schedule, berth beam limits, Dhamra berth, transfer service, or
   port-specific commercial tariffs are available.
3. Congestion distributions are incomplete and freight/congestion dependence
   is unspecified.
4. Most S1-S10 input values are absent; cases have not been executed.
5. Baseline replay cannot claim real savings on synthetic target data.

Phases 4-5 pass synthetic deterministic implementation tests only.
Operational optimization remains blocked until the Action Plan is approved
and current vessel particulars, allowable port/berth limits, tide slots,
commodity permissions, transfer services and commercial tariffs are verified
and effective-dated. No official acceptance scenario, commercial saving or
operational recommendation is claimed. See
[EXTENDED_MILP_FORMULATION.md](EXTENDED_MILP_FORMULATION.md) and the Phase 5
model documents for implemented boundaries.

## Phase 7 boundary

The stochastic layer evaluates bounded supplied complete plans and booking
alternatives. It preserves the existing deterministic, tide and transfer
layers and adds weighted scenario costs, expected risk metrics and one
binary variable per complete candidate. It does not create a full multi-cargo
MILP, continuous schedule or recourse policy. Synthetic demonstrations and
tests are the only evidence added in this phase.

## Phase 7.5 audit

The stochastic candidate validator now rejects forged cost arithmetic and
positive-probability infeasible scenarios. Booking offsets propagate schedule
dates and horizons. Supplied joint distributions are checked against freight
and congestion marginals. Candidate completeness remains bounded by supplied
complete plans.

## Phase 8 synthetic acceptance

The acceptance runner loads isolated S1-S10 fixtures, executes representable
synthetic checks, and emits JSON/CSV/Markdown reports. S2 remains blocked.
No official operational scenario is executed or marked formal PASS.
