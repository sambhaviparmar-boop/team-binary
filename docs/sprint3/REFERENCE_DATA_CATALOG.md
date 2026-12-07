# Sprint 3 Reference Data Catalog

## Status conventions

This catalog separates source-provided reference values from operationally
verified constraints. A value is usable only for its stated scope. `Review
value` and `research-stage` entries must not establish production feasibility.
The Action Plan instructs the team to verify every `[Verify]` value against a
primary source before mentor-facing results (p. 2).

## Vessel classes and candidate particulars

| Class / record | Value | Unit | Source | Verification / assumptions |
|---|---:|---|---|---|
| Capesize typical range | DWT 120,000-200,000; laden draft 16-18 | tonnes; m | Action Plan §6.3, p. 7 | Review value, marked `[Verify]`; not an individual vessel or capacity guarantee. |
| Panamax typical range | DWT 60,000-80,000; laden draft 12-14.5 | tonnes; m | Action Plan §6.3, p. 7 | Review value, marked `[Verify]`; no LOA/beam/light-draft specifics. |
| Supramax/Handymax combined range | DWT 35,000-60,000; laden draft 10-12.8 | tonnes; m | Action Plan §6.3, p. 8 | Review value; source does not allocate values between the two subclasses. |
| Handymax / Supramax individual particulars | Not supplied | — | Action Plan §§3.2 and 6.3, pp. 4, 8 | Keep separate class fields missing; do not copy the combined range into each class. |
| Capesize synthetic scenario | Nominal DWT 150,000; cargo 120,000 | tonnes | `Data Collection/08_Code_and_Handover/scripts/capesize/capesize_config.json` | Assumed research-series inputs for Paradip and Visakhapatnam. Not vessel-specific hydrostatics or verified usable capacity; no Haldia scenario. |
| Existing Panamax route examples | Nominal DWT 72,000; scenario cargo 55,000-60,000 | tonnes | `Data Collection/05_Port_and_TradeLane/route_configuration.csv` | Candidate scenario values only; not a general Panamax profile or observed fixture. |

No verified vessel-specific LOA, beam, arrival/laden/light draft, hydrostatics,
TPC, bunkers/stores adjustment, usable capacity, speed, fuel consumption or
daily cost was identified. The record-level gaps are in
[`config/sprint3/vessel_specs.toml`](../../config/sprint3/vessel_specs.toml).

## Port and berth reference values

The existing export contains 13 berth rows, all `partially_verified`. These
are source-backed research references but may be conditional or stale.
`allowable_draft_m` remains blank for Haldia because design draft/current depth
is not a current allowable vessel draft. The 13 entries and full provenance
are in [`port_berth_constraints.toml`](../../config/sprint3/port_berth_constraints.toml).

| Port / berth family | Repository value | Unit | Source | Status / caveat |
|---|---|---|---|---|
| Haldia New Berths 1-3 | Design draft 10.0, 12.2, 12.2; present depth 7.1, 8.1, 9.1; LOA 238, 239, 239; design maximum DWT 75,000 | m; tonnes | `berths_read_only_export.csv`, `002_seed_berths_research.sql`; Syama Prasad Mookerjee Port Authority FY2024-25 report | Partially verified. Design draft and depth are not allowable draft; LOA/DWT need current operating confirmation. |
| Haldia general review range | About 7.5-8.5 draft | m | EPAM review §3B; Action Plan §§1.2, 6.3, pp. 2, 7 | Review value only; no slot/berth-specific current draft. |
| Paradip New Coal Import Berth | Published reference draft up to 16.0; LOA up to 300 | m | `berths_read_only_export.csv`, `002_seed_berths_research.sql`; Paradip Port Authority berth specifications | Partially verified; tide/arrangement conditioned. |
| Paradip coal berths 05-08 | Published reference draft 14.5; LOA 300 | m | Same repository export/seed and port authority reference | Partially verified; current conditions and berth-specific permission still apply. |
| Visakhapatnam EQ1 / EQ7 | Published reference draft 14.5; LOA 240 | m | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; beam absent. |
| Visakhapatnam WQ2 / WQ3 | Published reference draft 13.5; LOA 240 | m | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; beam absent. |
| Visakhapatnam VGCB | Published reference draft 18.1; LOA 300; berth design DWT 200,000 | m; tonnes | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; draft is tide/operating conditioned; design DWT is not an individual vessel limit. |
| Dhamra | No port/berth record in inspected Sprint 1 reference export | — | Action Plan §3.1 p. 3 says no Dhamra berth data; repository `README.md` | Missing. Do not invent a berth, allowable draft or port ID. |

The Plan's draft ranges and seeded `max_draft_m` values are not automatically
interchangeable. The reference export deliberately leaves Haldia allowable
draft empty. Beam limits, current channel/UKC restrictions, dated berth
availability and current permission by vessel/commodity are not supplied.

## Tide windows and waiting

No date-specific source tide table, tidal slot or current allowable-draft
schedule is present in the inspected repository. The Plan requires at least
six Haldia/Sandheads spring/neap slots (task DM-6, p. 10), but supplies no
actual timestamps or validated window values.

| Value | Source | Status |
|---|---|---|
| S1 neap-tide limit: 7.8 m | Action Plan §9, p. 11 | Acceptance scenario condition only, not a tide observation or general port limit. |
| Example spring increase: `+0.7 m` | Action Plan §6.5, p. 9 | Explicitly an example marked `[Verify]`; not populated as data. |
| Six or more slots | Action Plan task DM-6, p. 10 | Requirement; no corresponding sourced rows exist. |

[`tide_windows.toml`](../../config/sprint3/tide_windows.toml) intentionally
has no operational records.

## Costs and congestion

| Cost / scenario input | Value | Unit | Source | Status / caveat |
|---|---:|---|---|---|
| Demurrage review range | 20,000-40,000 | USD/day | EPAM review §2; Action Plan §§6.4 and 7 DM-4, pp. 8, 10 | Broad mentor/review range, not a port tariff or contract rate. |
| Vessel hire sensitivity | 20,000-35,000 | USD/day | Capesize research README, “Anchor review” | Assumed illustrative round-voyage sensitivity; not an actual quote. |
| Fuel consumption sensitivity | 43 | tonnes/day | Same repository README | Assumed illustrative vessel value, not tied to an eligible vessel. |
| Fuel price sensitivity | 500-700 | USD/tonne | Same repository README | Assumed illustrative sensitivity; no VLSFO quote/contract. |
| Port/other cost sensitivity | 200,000-450,000 | USD/round voyage | Same repository README | Combined rough assumption, not a separated port, handling or transfer tariff. |
| Paradip congestion stress | Wait greater than 5 days at 15% | days; scenario weight | Action Plan §9, p. 12 | S5 test condition only; other scenario values and the complete distribution are missing. |
| Congestion labels | Normal, moderate, severe | — | Action Plan §6.6, p. 9 | Example scenario names; no wait values or marginal probabilities supplied. |

No verified port/berth dues, handling tariff, laytime, despatch, waiting charge,
lighterage/transshipment tariff, barge capacity, transfer loss or commodity
handling rate is in the reviewed repository. Assumed sensitivities are kept
out of the production cost `records` in
[`operational_costs.toml`](../../config/sprint3/operational_costs.toml).

## Forecast provenance and scenario weights

- Current verified database: 21,912 freight observations across 12 scenarios.
- Frozen forecast support: 12 trained route/vessel/commodity combinations at
  30 and 60 days; outputs are positive, ordered Q10/Q50/Q90 in `USD/DMT`.
- Target data is synthetic; BDI/BPI inputs are synthetic proxies.
- Four Capesize series are synthetic and limited to Paradip and
  Visakhapatnam; no Capesize-Haldia forecast is supported. The Action Plan's
  older dependency text (§3.2, p. 4) and BCI/BPI proxy proposal (§6.3, p. 8)
  do not supersede the verified frozen-model contract.
- Plan-defined quantile point weights are Q10 0.30, Q50 0.40, Q90 0.30:
  total 1.00. This is a discrete scenario approximation, not an empirically
  estimated forecast mean.
- Freight/congestion independence is not specified. Joint probabilities are
  blocked until dependence and a complete congestion distribution are
  approved.

See [`stochastic_scenario_weights.toml`](../../config/sprint3/stochastic_scenario_weights.toml)
and [FORECAST_INTEGRATION_CONTRACT.md](FORECAST_INTEGRATION_CONTRACT.md).

## Unit conventions and source tags

The forecast rate is `USD/DMT`. Cargo must declare `WMT` or `DMT`. Convert
`WMT` to `DMT` only with a measured moisture fraction and named basis:
`DMT = WMT * (1 - moisture_fraction)`. No moisture value or conversion basis
was found for the acceptance cases. Preserve `verified`, `research_stage`, `review_value`, `assumed`, `synthetic`,
and `derived_proxy` as distinct source tags; never
promote a candidate/reference value to verified based on numerical
plausibility.

## Requirement-to-config mapping

| Data structure | Location | Current populated values |
|---|---|---|
| Vessel class research ranges and synthetic scenario-only particulars | `config/sprint3/vessel_specs.toml` | Action Plan class ranges and explicitly labelled repository scenario inputs; unknown vessel particulars blank. |
| Berth source/reference limits | `config/sprint3/port_berth_constraints.toml` | 13 partially verified existing berth rows and separate review-only port ranges; allowable current limits remain blank where unsupported. |
| Tide schedules | `config/sprint3/tide_windows.toml` | Empty operational records; sourced requirements only. |
| Cost inputs | `config/sprint3/operational_costs.toml` | Review demurrage range and isolated assumed sensitivity ranges; no production tariffs. |
| Congestion scenarios | `config/sprint3/congestion_scenarios.toml` | S5 stress condition only; incomplete and not calibrated. |
| Scenario weights | `config/sprint3/stochastic_scenario_weights.toml` | Plan quantile weights sum to 1; congestion/joint weights blocked. |
| Acceptance definitions | `config/sprint3/acceptance_scenarios.toml` | S1-S10 business logic, explicit unknowns and `not_run` status. |

## Additional Sprint 3 datasets

The [source manifest](../../reports/sprint3/source_manifest.json) catalogs the
vessel and demurrage CSVs. Both were received, structurally validated and
screened; DWT bands and implied demurrage rates are derived research data.
Neither input is source-verified or operationally approved. Original publisher,
extraction date, license, dimensional semantics and contract linkage are not
established. Neither input supplies a lighterage tariff.

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.
