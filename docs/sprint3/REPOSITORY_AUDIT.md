# Sprint 3 Repository Audit

## Scope and repository state

Audit performed on branch `feature/sprint3-optimization`, created from
`240b7b1` (`main` / `origin/main`, the Sprint 2 merge head). The worktree
already contained untracked `verification_output/` evidence before this audit;
it was left untouched. No database connection, database write, notebook
change, model retraining, dependency installation, commit, or push was made.
The repository-root `.env` was not read or copied.

The Sprint 3 readiness report and forecast contract were read:

- [`verification_output/SPRINT3_READINESS_REPORT.md`](../../verification_output/SPRINT3_READINESS_REPORT.md)
- [`verification_output/sprint2_diagnostic/sprint3_forecast_contract.md`](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md)

**Phase 1 source status:** the Action Plan and EPAM review were unavailable
during this initial audit. They were subsequently added under
[`references/`](references/) and read during Phase 2.5. The Action Plan is
draft v1.0 dated 27 November 2026 and says it is for team/mentor review; final
approval is not evidenced by the PDF. The exact S1-S10 business logic and
citations now appear in [REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md).

## Existing capabilities and reusable components

| Area | Existing asset | Reuse / limitation |
|---|---|---|
| Forecast inference | `FreightForcasting/forecast_inference.py` | Reuse the frozen `ForecastInference`; it validates its bundle and calibration sidecar and predicts only at its supported horizons. Do not retrain, replace, or change it. |
| Forecast features and horizons | `FreightForcasting/freight_features.py` | Reuse the existing 30-feature order and 30/60-day horizon definitions. Preserve point-in-time feature requirements. |
| Data loading and provenance | `FreightForcasting/freight_data.py` | Reuse the validated, read-only database and research-CSV loaders and their provenance checks. |
| Forecast verification | `FreightForcasting/verify_capesize.py` | Reuse as a regression check; it compares DB/CSV data and forecast behavior. |
| Relational reference data | `Data Collection/04_Database/sql/001_schema.sql` | Existing `ports`, `berths`, `trade_lanes`, `lane_distances`, `data_sources`, freight and market observations support reference joins. Do not alter the base schema. |
| Route and berth research | `Data Collection/05_Port_and_TradeLane/route_configuration.csv`, `berths_read_only_export.csv`, `Data Collection/04_Database/sql/002_seed_berths_research.sql` | Research-only candidates with explicit limitations; not enough to assert operational feasibility. |
| Ingestion and provenance patterns | `Data Collection/08_Code_and_Handover/scripts/` | Reuse source registration, validation, transaction, and provenance conventions for any later additive ingestion. |
| Existing predictive risk output | `FreightForcasting/data/processed/forecasts/risk_reward_probability_matrix.json` | Illustrates a JSON-export pattern, but is not an optimization decision API or an acceptable source of cost assumptions. |

### Forecast support boundary

The frozen model has 12 trained route/vessel/commodity combinations and
supports horizons of 30 and 60 days. All forecast values are `USD/DMT`; the
target data is synthetic and BDI/BPI inputs are synthetic proxies. The
supported combinations must be read from the validated trained-scenario
contract, not extrapolated from candidate route configuration. Capesize to
Haldia and every untrained combination must return a typed unsupported-case
result. No Capesize Haldia forecast may be fabricated.

The readiness report classifies functional readiness as **ready with
limitations**, strict Sprint 2 serialized-booster equality as **failed**, and
real-market validation as **blocked**. Numerical forecast verification does
not make the synthetic rates operational market estimates.

## Data model and operational constraints found

The database schema already contains source-aware port, berth, lane, distance,
freight, market, ingestion, and validation records. The current berth research
export has 13 rows, all `partially_verified`. Haldia rows intentionally have
no loaded allowable draft: reported design draft and present depth are not
current allowable vessel drafts. Paradip and Visakhapatnam draft values have
tide or operating-condition qualifications. The route configuration has
candidate lanes, assumed coordinates, derived distance proxies and scenario
quantities; it is not evidence of booked voyages or verified navigational
distances.

The inspected schema and exports do not provide a complete, current set of:

- Individual vessel particulars and usable cargo capacity, including draft,
  LOA, beam, DWT and any other mandatory class/berth restrictions.
- Date-specific allowable drafts, tidal predictions/windows, channel limits,
  current berth availability, and verified vessel/berth/commodity permission.
- Port/berth handling rates, laytime terms, demurrage, waiting, port, lighterage,
  transshipment and transfer-loss costs.
- Cargo moisture basis for converting wet tonnes (WMT) to dry metric tonnes
  (DMT).
- Current, approved market observations for a real-world expected-freight
  objective.

These are input-data blockers, not values to be inferred from vessel class,
design depths, proxy distances, or assumed scenario quantities.

## Python and OR-Tools / SCIP feasibility

At Phase 1 audit time, the project-local interpreter reported Python
`3.13.17` on Apple Silicon (`arm64`); OR-Tools was not installed and
`requirements.txt` did not declare it. A non-installing binary-only pip
resolution check selected
`ortools-9.15.6755-cp313-cp313-macosx_11_0_arm64.whl`, so a compatible Python
3.13 ARM64 wheel is available. The upstream macOS installation guide documents
Python 3.8+ and tested Intel/Apple Silicon configurations. Sources:

- [OR-Tools macOS pip installation](https://developers.google.com/optimization/install/python/pkg_mac)
- [OR-Tools Python installation options](https://developers.google.com/optimization/install/python)
- [OR-Tools MIP example and SCIP usage](https://developers.google.com/optimization/mip/mip_example)

Phase 2 subsequently installed OR-Tools 9.15.6755 and pytest 9.2.0 from
`requirements-sprint3.txt` without changing the existing base pins. `pip
check` passed, the `SCIP` backend was available as SCIP 10.0.0, and a
known-optimum integer program passed. A separate SCIP license review remains
before production use. Upstream documentation notes that some third-party
solver configurations may require a source build; the tested wheel satisfied
this environment's SCIP requirement.

## Proposed additive component set

The component locations below are proposals, not files created by this audit.
Full contracts, dependencies and verification criteria are in
[`TECHNICAL_ARCHITECTURE.md`](TECHNICAL_ARCHITECTURE.md).

| Proposed component | Purpose |
|---|---|
| `optimization/schemas.py`, `vessel_intake.py` | Typed provenance/forecast status contracts and fail-closed required-field validation. |
| `optimization/forecast_adapter.py` | Interface to the frozen forecast contract; implementation remains future work. |
| `optimization/data_loader.py` | Read-only reference-data loader interface; implementation remains future work. |
| `optimization/solver.py` | SCIP capability factory; no maritime model is implemented. |
| `optimization/oracle.py` | Independent brute-force verification interface; enumeration remains future work. |
| `optimization/explainer.py`, `api_contract.py` | Explainability/API contract interfaces; no HTTP/Sprint 4 service. |
| `Data Collection/04_Database/sql/004_sprint3_optimization.sql` | Future additive migration for missing source-backed inputs and run/decision audit records; do not apply until approved. |
| `Data Collection/08_Code_and_Handover/scripts/ingest_optimization_reference.py` | Future validated ingestion of approved reference data; no synthetic fillers. |
| `tests/sprint3/` | Initial config, missing-data, SCIP, SQL-structure, import and forecast regression tests; Action-Plan acceptance tests remain blocked. |

The existing forecasting, ingestion, and database behavior remains unchanged.
Phase 2 added a provisional migration and dependency manifest. Phase 2.5
revised migration 004 against the newly readable requirements and applied the
complete applicable Sprint 1 initialization path plus migration 004 twice on
a new disposable database. The verified database remains untouched. The full
solver remains unimplemented.

## Highest-priority blockers and risks

1. **Draft approval / cross-sprint mismatch:** confirm the draft Action Plan
   and reconcile its outdated Sprint 2 inventory with the current frozen
   model before treating its values as an approved execution baseline.
2. **No verified operational feasibility data:** obtain effective-dated
   vessel, port, berth, tide, and channel restrictions before allowing a
   physical-feasibility claim.
3. **No complete cost/stochastic model:** Plan-defined Q10/Q50/Q90 point
   weights exist, but congestion weights and freight/congestion dependence
   do not. Handling, waiting, port, demurrage and transfer tariffs are absent.
4. **WMT/DMT ambiguity:** conversion requires a cargo moisture value and
   declared moisture basis; otherwise reject rather than assume.
5. **Forecast evidence limitations:** synthetic targets/proxies and the
   unresolved Sprint 2 strict serialization failure prohibit presenting
   results as validated market forecasts.
6. **Operational readiness:** SCIP is installed and passed a toy solver test,
   but that does not validate maritime inputs or a complete solver.

Until blockers 1–5 are resolved, no production recommendation or
operational-feasibility claim is allowed.
