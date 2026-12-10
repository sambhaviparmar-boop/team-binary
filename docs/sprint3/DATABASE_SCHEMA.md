# Sprint 3 Database Schema

## Status and migration boundary

`Data Collection/04_Database/sql/004_sprint3_optimization.sql` is a revised,
provisional additive proposal aligned with Action Plan §6.2 (p. 7) and the
physical/stochastic model in §§6.3-6.6 (pp. 7-9). It has **not** been applied
to the verified database on port 55433. It contains no production seed rows.
Final source approval, retention, backup and rollback review remain required.

The repository contains Sprint 1 migrations `001_schema.sql`,
`002_seed_berths_research.sql` and `003_extend_derived_distance_proxies.sql`.
The local next number is 004. The Action Plan calls its new file
`005_sprint3_schema.sql`; this naming difference is recorded rather than
renumbering the existing local migration sequence.

## Existing canonical entities

The migration references and does not recreate or copy:

- `data_sources` — source registration and provenance.
- `ports` — canonical port identity.
- `berths` — canonical berth and its parent port.
- `trade_lanes` — canonical route, commodity and vessel-class scenario.

Forecast rows link to `trade_lanes.lane_id`; port/berth constraints link to
the existing master IDs. Do not copy route/port/berth master fields into new
reference tables. Port/berth parent consistency and route/vessel/commodity
consistency must be checked by the repository layer.

## Proposed additive tables

| Table | Contents and integrity rules |
|---|---|
| `vessel_specs` | Effective-dated vessel/class specs: DWT range, LOA, beam, light/laden/max draft, usable capacity, TPC, speed, fuel use and daily cost/currency. Numeric physical values are positive; DWT min cannot exceed max; light draft must be below laden draft; daily cost and currency are both present or both absent. Each row has source ID/reference, data type, verification status and source tag. Nullable fields allow incomplete research records but do not make a candidate feasible. |
| `port_constraints` | Exactly one existing port or berth; generic constraint code/value/unit plus typed draft, LOA, beam, DWT, berth type and commodity-permission fields. Sourced, effective-dated and status-tagged. Partial unique indexes avoid same-scope duplicate sourced constraints. |
| `tide_windows` | Exactly one port or berth, start/end timestamps, optional slot ID/duration, spring/neap type, allowable draft, tide height/datum and source/status. Requires `end > start`; if slot duration is given it cannot exceed window duration. Missing allowable draft is not unrestricted draft. |
| `transfer_options` | Lighterage/transshipment service path with canonical origin/intermediate/destination port FKs, named transfer location (for example a sourced anchorage), capacity, throughput, loss fraction, delay, effective period and provenance. Transshipment requires an intermediate port. Does not create Dhamra or Sandheads master data. |
| `cost_parameters` | Nonnegative amount, explicit currency and unit basis scoped to exactly one port, berth, trade lane or transfer option. Supports freight/voyage/bunker/port/handling/demurrage/waiting/transfer codes without embedding tariff defaults. |
| `scenario_definitions` | Versioned canonical JSON scenario with SHA-256, source, tag and type (`stochastic`, `acceptance`, `baseline`, `stress`). Only stochastic records have a probability weight; acceptance and baseline definitions have none. |
| `congestion_scenarios` | Delay in days and throughput multiplier for exactly one port or berth, linked to a scenario definition and source. Complete probability sets are validated by application logic. |
| `forecast_distributions` | Canonical lane FK, as-of/target dates, horizon 30/60, positive ordered Q10/Q50/Q90, `USD/DMT`, target/index type, model/calibration/feature digests, model version, provenance, verification status and source tag. Check target date equals as-of plus horizon. |
| `optimization_runs` | Run UUID/status/type (optimizer or B0/B1/replay), request/input/provenance snapshots, scenario version, objective rule/value/currency, solver/model/Git identity, binding constraints, runner-up, result summary and error. |
| `optimization_results` | Ordered result rows for vessel/berth/lane, optional forecast/scenario/transfer FKs, direct/lighterage/transshipment mode, booking offset 0/30/60, quantity/unit, expected cost/currency/basis and explanation JSON. Transfer FK is required for transfer modes and absent for direct mode. |

`optimization_results.berth_id` resolves its parent port through the canonical
`berths` row. It does not duplicate `port_id`.

## Provenance and constraints

- Every persisted reference/scenario/cost/transfer/forecast row requires an
  existing `data_sources` key, source record reference, data type, verification
  status and source tag.
- Source tags distinguish `verified`, `research_stage`, `review_value`,
  `assumed`, `synthetic`, `derived_proxy` and `missing`; a tag does not itself
  make a record eligible.
- `ON DELETE RESTRICT` protects lineage and historical results.
- DDL enforces positive dimensions/rates/quantities, nonnegative costs/delays,
  valid currency form, quantile ordering, supported horizon, date ranges,
  mode/unit/type enumerations and digest format.
- No migration defaults, seed values or inferred port/vessel constraints are
  introduced.
- Sum of weights per stochastic set/version, completeness of congestion
  distributions, port/berth parent consistency, source freshness and
  operational eligibility require application-level checks.
- Joint freight/congestion scenario probabilities are not stored/derived
  until the dependence policy is approved.

## Requirements review and limitations

Compared with the original nine-table draft, the revised proposal:

1. Adds vessel inputs needed by Action Plan §6.2 (`DWT min/max`, light/laden
   draft, TPC, speed, fuel and daily cost).
2. Adds typed port/berth dimensions, berth type and commodity permission for
   C4/C8.
3. Adds tide slot/type/duration fields for C5 and the Haldia/Sandheads
   tradeoff.
4. Adds `transfer_options` plus transfer-scoped costs for lighterage and
   Dhamra transshipment capacity/delay/loss/cost.
5. Allows acceptance/baseline scenario definitions without fictitious
   probabilities while retaining a weight for stochastic definitions.
6. Stores congestion delay in days, explicit forecast target/model version,
   booking offset, baseline run type, objective details, binding constraints,
   runner-up and Git identity.

The schema cannot supply missing operational data. Haldia design draft and
present depth remain different from allowable draft; Dhamra and current
date-specific tides remain absent; no values are seeded. Existing berth
records are research-stage and partially verified.

## Disposable-database validation evidence

The complete applicable Sprint 1 initialization path was executed on a
dedicated disposable TimescaleDB: `001_schema.sql`, route configuration
ingestion (7 candidate routes), `002_seed_berths_research.sql` (13 berth
rows), `003_extend_derived_distance_proxies.sql` (0 additional rows for this
fixture), then revised `004_sprint3_optimization.sql` twice.

Both migration executions succeeded. The final schema contains 10 Sprint 3
tables; the public schema has 207 PostgreSQL constraints. All ten Sprint 3 tables contain zero
seed rows. The disposable container used a tmpfs data directory and was
stopped/removed after validation. The verified database was not connected to
by the migration test. A subsequent read-only check of the verified database
still found 21,912 freight observations across 12 scenarios and no Sprint 3
tables.

The final Phase 2.5 report records actual command outcomes and whether the
disposable-database check was executed.
