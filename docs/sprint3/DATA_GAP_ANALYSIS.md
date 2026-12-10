# Sprint 3 Data Gap Analysis

## Current evidence

The Sprint 3 Action Plan and EPAM review are now readable and transcribed in
[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md). The Action Plan
is labelled draft v1.0 for team/mentor review and marks several values
`[Verify]`; its final approval is not evidenced in the PDF.

Sprint 1/2 provide a provenance-aware PostgreSQL/TimescaleDB schema,
candidate route and berth references, and a frozen probabilistic forecast.
They do not constitute an operational vessel/port/cost dataset:

- The verified database has 21,912 freight observations across 12 scenarios.
  Targets are synthetic; BDI/BPI inputs are synthetic proxies.
- The frozen model supports 12 trained route/vessel/commodity combinations
  and only 30/60-day horizons, with ordered positive Q10/Q50/Q90 in `USD/DMT`.
  Capesize-Haldia remains unsupported.
- Four synthetic Capesize series cover Paradip and Visakhapatnam. The Action
  Plan's older dependency inventory says no Capesize model and proposes a
  BCI/BPI proxy; the current model uses no BCI input. This mismatch is
  documented, not "resolved" by changing the model or fabricating forecasts.
- Strict Sprint 2 serialized-booster equality remains failed; observed
  real-market validation remains blocked.
- The repository berth snapshot has 13 rows, all `partially_verified`.
  Haldia draft is intentionally NULL in the database; its design draft and
  present depth are not current allowable drafts.
- Existing route/berth configuration has assumed or derived values and does
  not establish navigational distances, actual fixtures or port permission.

See [REFERENCE_DATA_CATALOG.md](REFERENCE_DATA_CATALOG.md) and
[SPRINT3_READINESS_REPORT.md](../../verification_output/SPRINT3_READINESS_REPORT.md).

## Required data inventory and gaps

| Domain | Available evidence | Required by plan | Gap / use decision |
|---|---|---|---|
| Forecast rates | Frozen Q10/Q50/Q90; synthetic `USD/DMT`; 12 combinations; 30/60-day horizons. | Exact scenario key, as-of/target dates, quantiles, digests and supported current rate for `beta=0`. | Reuse frozen inference only. Reject unsupported tuple/horizon and missing current rate. No Capesize-Haldia forecast or inferred route mapping. |
| Vessel classes | Action Plan typical ranges: Capesize 120k-200k DWT/16-18 m laden draft; Panamax 60k-80k/12-14.5 m; combined Supramax/Handymax 35k-60k/10-12.8 m. | Candidate-specific DWT, usable capacity, light/laden draft, LOA, beam, TPC/hydrostatics, speed, fuel use and daily cost. | Plan values are `[Verify]` review ranges, not vessel profiles; Supramax/Handymax values cannot be split. Repo's 150k DWT/120k cargo Capesize inputs are synthetic research scenario assumptions only. |
| Port / berth | 13 partially verified berth rows with some published reference draft/LOA/cargo type; source citations. | Current/effective allowable draft, LOA, beam, berth type, commodity permission, availability, channel/UKC and tide conditions. | Haldia design draft/current depth not allowable draft; beam missing; Paradip/Vizag limits conditional; Dhamra port/berth absent. |
| Tide / waiting | Plan scenario S1 fixes 7.8 m for its neap-tide case; illustrative +0.7 m spring increment is marked `[Verify]`. | Date-specific spring/neap windows, at least six Haldia/Sandheads slots, allowable draft, datum, arrival/waiting and source. | No real tide windows or schedule. Do not materialize 7.8 m as a general limit or +0.7 m as observed. |
| Distances / voyage | Existing candidate lanes and derived proxy distances; route IDs and synthetic cargo examples. | Verified sailing distances for lanes in scenarios, ETA from speed and routing, bunker inputs. | Distances are not verified navigation tracks. Plan DM-5 requires route-lane replacement or explicit warnings; no route evidence for each acceptance case. |
| Cargo | Scenario plan supplies coking coal in S2, coal/berth behavior in S3, and approximately 40,000 tonnes in S8. | Exact quantity, commodity, origin/destination, WMT/DMT, moisture basis, laycan, split/shortfall rules and discharge rate. | Most fields unspecified. S8 unit/moisture basis unspecified. No moisture data; refuse WMT-to-DMT cost conversion without a measurement and basis. |
| Handling / transfer | Plan names Sandheads lighterage and Dhamra transshipment. | Transfer location/path, compatible barges or vessels, capacity, throughput, loss, delay, weather limits and tariff. | No service, capacity, loss or tariff records; Dhamra berth reference missing. |
| Costs | EPAM broad demurrage range USD 20k-40k/day; existing Capesize research README contains illustrative hire/fuel/port sensitivities. | Approved per-port/berth demurrage, laytime, waiting, vessel hire, ocean freight, port dues, handling, bunkering, transfer and currency policy. | Review range is not tariff. Repository cost sensitivities are explicitly assumptions and must not be used as approved production costs. |
| Congestion | Action Plan S5: Paradip delay >5 days at 15%; §6.6 examples normal/moderate/severe. | Complete effective-dated per-port delay distributions with probabilities summing to one. | One stress condition only; other values and calibration source absent. |
| Joint stochastic policy | Q10/Q50/Q90 weights 0.3/0.4/0.3, sum 1.0, expressly set by Plan. | Joint rates/congestion weights and an approved dependence assumption. | Plan says "crossed" but does not state independence. Do not multiply marginal weights or compute expected cost until joint policy and complete congestion inputs are approved. |
| Scenario fixtures | Exact S1-S10 business logic is transcribed. | Numeric inputs sufficient to test outcomes and an independent oracle. | IDs and expected logic exist, but most quantities, routes, candidates, tariffs, windows and numeric expected outcomes are missing. |
| Baseline | Plan specifies B0/B1 and common synthetic 2022-2025/10-case comparison. | Frozen baseline implementation and same inputs/cost basis across strategies. | No historical real costs/tariffs. Results must remain indicative and synthetic; no savings number before implementation. |
| Data governance | Existing `data_sources`, ingestion runs, validation results and provenance notes. | Source ID, reference, tag, status, effective date, capture/as-of time and snapshot identity per input. | Reuse existing source table; no source rows or operational data should be seeded by migration. |

## Probability and expected-cost semantics

The Action Plan explicitly chooses discrete point weights:

`E_3pt[R] = 0.3 * Q10 + 0.4 * Q50 + 0.3 * Q90`

The weights sum to 1.0, but this is an expected value only under that
three-point approximation. It is not a statistically established mean of the
forecast distribution. Quantile labels do not imply those weights. Similarly,
the congestion condition in S5 (15% probability for >5 days) does not define a
full congestion distribution. The Action Plan never states independence
between freight and congestion; a Cartesian-product probability model remains
blocked until joint dependence is approved.

## Reference and provenance tiers

1. **Verified operational input:** current, primary-source-backed, within
   effective dates and approved verification state. None of the current
   vessel/tide/cost/transfer evidence qualifies as a complete production set.
2. **Research-stage reference:** source identified, but conditional, partial,
   stale, or awaiting marine verification. Existing berth values and Plan
   class ranges belong here; they cannot alone prove feasibility.
3. **Assumed/synthetic sensitivity:** explicit synthetic test-only inputs
   with unit/source/assumption tag. Do not describe as an actual voyage,
   tariff, forecast of observed market, or recommendation.
4. **Missing, stale, conflicting or unsupported:** return a field-specific
   `blocked_data`, `unsupported` or `infeasible` result; do not omit a hard
   constraint or substitute a default.

## Required evidence to close blockers

- Approval of the draft Action Plan and resolution of its cross-sprint
  mismatch with the current frozen Sprint 2 model.
- Current port-authority/marine evidence for allowable draft, tide windows,
  channel/UKC, berth limits, cargo permissions and availability at the
  selected date.
- Source-backed vessel particulars and usable cargo capacity in actual
  loading condition.
- Dhamra port/berth and transfer service evidence, plus Sandheads lighterage
  capacity, schedule, weather limits, loss and cost.
- Effective tariffs/charter terms for freight, demurrage, laytime, waiting,
  handling, port dues, bunker and transfer costs.
- Complete congestion distributions and approved joint-dependence policy.
- Cargo weight and moisture data/basis for WMT inputs.
- Numeric fixture inputs for each acceptance scenario and an approved
  no-feasible/unserved-demand policy.
- Frozen B0/B1 definitions and common baseline/replay cost inputs.

The revised additive migration is documented in
[DATABASE_SCHEMA.md](DATABASE_SCHEMA.md). It was not applied to the verified
database.

## Phase 4 deterministic development evidence

The bounded single-cargo direct-shipping selector and its independent
brute-force checker are implemented in `optimization/solver.py` and
`optimization/oracle.py`. This does not close any operational data gap:

- The optimizer requires explicit candidate rates and units, but no
  production freight, port, handling, waiting, demurrage, bunker or hire rates
  are currently available.
- The CLI and solver/oracle tests use isolated synthetic vessel/port fixtures
  and synthetic cost schedules. Those fixtures are not source evidence and
  cannot support a booking, savings estimate or operational feasibility
  claim.
- Existing missing moisture/basis data still blocks any WMT-to-DMT cost
  conversion unless a test explicitly labels the supplied moisture as
  synthetic.
- The implemented direct-only model does not resolve missing transfer service,
  tide timing, laycan/ETA, stochastic congestion, joint-probability, booking
  timing or B0/B1 baseline inputs.
- Official S1-S10 scenarios remain incomplete and unexecuted; passing bounded
  development tests does not count as acceptance.

Operational optimization remains blocked until the source data and governance
gaps above are closed and the Action Plan baseline is approved.

## Phase 5 deterministic tide/transfer implementation

Phase 5 adds evaluators for explicit tide windows, waiting/demurrage,
single-operation lighterage and two-leg transshipment, plus a bounded
complete-plan selector and independent checker. This is executable logic,
not new maritime evidence. It does not close any operational gap:

- Tide slots, allowable drafts, transit/handling durations and timestamps are
  explicit synthetic inputs; no tide schedule or prediction source has been
  added.
- Waiting and demurrage formulas require explicit contract terms and rates;
  no verified port-specific laytime, waiting or demurrage schedule is
  available.
- Lighterage fixtures do not establish a real Sandheads service, capacity,
  throughput, loss, weather limit or tariff.
- Transshipment fixtures do not establish a Dhamra berth, service,
  availability, throughput, storage terms or tariff.
- The candidate selector receives complete precomputed plans. It does not
  derive voyage ETA, optimize booking/laycan, generate routes or solve the
  full Action Plan C1-C9 model.
- The independent oracle verifies internal consistency of supplied plans,
  not the truth or operational currency of source records.
- Sprint 2 forecasts, stochastic congestion/joint probabilities, B0/B1
  baselines and official S1-S10 acceptance remain unimplemented or unrun.

All Phase 5 tests and demonstration values are synthetic development
evidence. Operational readiness remains blocked by Action Plan approval,
primary-source marine data and effective commercial terms.

## Phase 6 forecast integration evidence

The existing frozen Capesize-inclusive bundle is now integrated through a
typed adapter. It supports exactly 12 verified research snapshot tuples and
30/60-day horizons. The 2025-09-01 integration origin is historical
retrospective evidence, not a current freight forecast.

The adapter does not close source or operational gaps:

- Forecast observations and BDI/BPI inputs remain synthetic.
- Q10/Q50/Q90 are model outputs for synthetic test data, not calibrated
  market uncertainty guarantees.
- Vessel particulars, ports, berths, tides, transfer services and commercial
  rates remain synthetic or missing.
- The adapter correctly rejects unsupported exact tuples; it does not create
  a physical route or forecast for Haldia/Dhamra/unknown combinations.
- Complete congestion distributions and freight/congestion dependence policy
  remain absent.

  ## Phase 8 data status

  The community BDI/BCI/BPI CSV contains 771 valid community-derived rows,
  257 per index. The verified database contains zero corresponding rows.
  The CSV is not official or independently approved market data. Verified
  database ingestion remains blocked pending approval. S1-S10 synthetic
  fixtures are separated from operational configuration.

## Phase 7 status

Phase 7 adds synthetic domain validation, Cartesian joint generation only
when independence is explicit, supplied-joint support, scenario demurrage,
booking alternatives and a bounded SCIP candidate selector. It does not close
any operational data gap or make congestion or spot-rate assumptions.
- WMT cargo conversion remains possible only with explicit moisture.

Phase 6 demonstrates Q50 deterministic freight selection only. It does not
establish shipping profitability, operational feasibility, or acceptance.

## Additional dataset evidence

The vessel CSV adds screened candidate research records, not verified LOA,
light/laden drafts, hydrostatics/TPC or usable cargo capacities. The demurrage CSV
adds reported claim amounts and durations plus implied rates, not contractual
rates, counted laytime, congestion observations or joinable voyage evidence.
The source, license and approval gaps remain open for both. Neither contains
lighterage tariffs. S2 remains blocked by Dhamra berth, route, transfer, cost
and forecast requirements. See the [integration report](../../reports/sprint3/DATASET_INTEGRATION_REPORT.md).

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.
