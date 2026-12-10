# Sprint 3 Mathematical Formulation

## Status and source

This is the requirements-aligned full Sprint 3 MILP specification and records
the bounded deterministic direct-shipping subset implemented in Phase 4. It
follows [FreightIQ_Sprint3_Action_Plan.pdf](references/FreightIQ_Sprint3_Action_Plan.pdf),
§§1.2-1.3 and 6.4-6.6 (pp. 2-3, 8-9), plus the MILP and physical-constraint
recommendation in [02_Team_Binary_FreightIQ_Review.md](references/02_Team_Binary_FreightIQ_Review.md),
§3B.

The Action Plan labels vessel, port and intake values `[Verify]`. Inputs below
must be source-backed and effective for the planned date. No result can be
computed from this document alone.

## Sets and indices

- `c in C`: cargo parcels.
- `v in V`: candidate vessels or class-level options with sourced particulars.
- `p in P`: discharge ports (Paradip, Haldia, Visakhapatnam, Dhamra).
- `b in B(p)`: eligible berths at port `p`.
- `m in M`: direct, lighterage or transshipment.
- `tau in T(p)`: dated tide/operating slots.
- `s in S`: joint freight/congestion scenarios with weights `pi_s`.
- `beta in {0, 30, 60}`: booking now, +30 days or +60 days.

Candidate combinations should be filtered only after explicit sourced
compatibility checks. A missing physical value must block that candidate; it
must not silently disappear as an unconstrained feasible option.

## Parameters

For cargo parcel `c`:

- `Q_c`: requested quantity, in declared `WMT` or `DMT`.
- `[L_c, U_c]`: laycan interval.
- commodity, required berth/handling type, moisture fraction and basis, and
  split/unserved policy.

For vessel `v`:

- `Qmax_v`: usable cargo capacity in tonnes (not DWT alone).
- `Dlight_v`, `Dladen_v`: light and laden draft in metres.
- `LOA_v`, `Beam_v`: length overall and beam in metres.
- optional hydrostatics/TPC curve, speed in knots, fuel use in tonnes/day and
  daily cost with currency/unit.

For port/berth `p,b` and slot `tau`:

- `Dmax_p,tau`: current allowable draft, including the applicable tide,
  channel and under-keel-clearance conditions.
- `LOAmax_b`, `Beammax_b`, berth type, commodity permission and availability.
- `LT_p,b`: allowed laytime.
- `DR_p,b`: demurrage tariff in a declared currency/day basis.
- sourced transfer capacity, throughput, loss, delay and lighterage /
  transshipment costs where the selected mode requires transfer.

For scenario `s` and booking choice `beta`:

- `R_v,s,beta`: freight rate in `USD/DMT`.
- `W_p,s`: congestion wait in days.
- `pi_s`: probability weight for the complete joint scenario.
- other sourced voyage, bunker, port, handling and waiting costs in normalized
  currency and unit basis.

## Unit normalization

Forecast cost is charged against dry tonnes:

`freight_cost = R_v,s,beta [USD/DMT] * Q_c [DMT]`

Only if a measured moisture fraction `M_c` and its basis are available may a
wet quantity be converted:

`Q_c^DMT = Q_c^WMT * (1 - M_c)`

Reject WMT-to-DMT conversion when moisture or basis is absent, invalid, or
inconsistent. Never multiply `USD/DMT` by WMT. Preserve original and
normalized values, units, moisture details, source and rule in the run
explanation.

## Vessel intake approximation

The Action Plan proposes the following linear draft approximation (§6.4,
p. 8):

`I_v(D) = clip(Qmax_v * (D - Dlight_v) / (Dladen_v - Dlight_v), 0, Qmax_v)`

Here the numerator/denominator use metres and `I_v` returns tonnes. This is a
simplification; real vessels need sourced hydrostatics/TPC data. The example
must stay behind one domain interface so it can be replaced. `Dmax` is a
parameter for each candidate berth/slot, so the resulting intake bound can be
precomputed per option. Do not extrapolate beyond light/laden draft or
silently assume a vessel capacity.

## Decision variables

- `x_c,v,p,b,m,beta in {0,1}`: choose the assignment/mode/booking option.
- `y_c,tau in {0,1}`: select a tide/time slot.
- `ell_c >= 0`: tonnes lightered or transshipped.
- `e_c,s >= 0`: excess laytime days in scenario `s`.
- `u_c >= 0` (or approved binary/slack): explicitly unserved quantity when
  the request policy permits reporting infeasibility.

The Action Plan's C1 says each parcel is assigned once and unserved slack is
explicit; a business rule must decide whether any partial/unserved quantity
is permissible. It must not be used to conceal unmet demand.

Link binary choices to quantities with bounds derived from request quantity
and verified capacity. Avoid arbitrary large big-M constants; document any
linearization and its valid finite bound.

## Objective

For a complete, explicitly weighted joint scenario set, minimize:

```text
sum_s pi_s * [
    sum_(c,v,p,b,m,beta) R_v,s,beta * Q_c^DMT * x_c,v,p,b,m,beta
  + expected demurrage: DR_p,b * e_c,s
]
+ lighterage / transshipment charges
+ voyage and bunker costs
+ port dues and handling charges
+ sourced waiting / vessel daily costs
```

The Plan's top-level objective is ocean freight + lighterage/bunkering +
`E[Demurrage]` (§1.2, p. 2); §6.4 (p. 8) additionally lists voyage/bunker,
port dues and waiting cost. Currency, charge basis, effective date and
normalization must be explicit. The objective must not contain assumed
commercial values as if they were verified.

## Constraints

The following IDs trace to Action Plan §6.4 (pp. 8-9):

**C1 — Assignment / explicit unserved demand**

Every parcel is assigned exactly once to a vessel, port, berth, mode and
booking time, or represented by explicit unserved slack according to the
approved request policy. No parcel silently disappears.

**C2 — Direct-mode draft and cargo intake**

For a selected direct call at `(p,b,tau)`:

`Q_c^DMT <= I_v(Dmax_p,tau)`

The relevant vessel arrival draft must be calculated from actual loading
condition / hydrostatics or the approved intake approximation.

**C3 — Transfer shortfall and capacity**

For a lighterage/transshipment option:

`ell_c >= Q_c^DMT - I_v(Dmax_p,tau)`

`ell_c <= transfer_capacity`

Enforce transfer throughput, transfer loss, time, location and vessel/barge
compatibility where supplied. A transfer mode without a sourced service and
cost is not a feasible alternative.

**C4 — LOA and beam**

For every selected vessel/berth:

`LOA_v <= LOAmax_b`

`Beam_v <= Beammax_b`

Remove impossible combinations before solve and retain auditable exclusion
reasons. The independent result checker must re-evaluate these limits.

**C5 — Tide-slot selection and waiting**

Select exactly one valid slot where a port is tide-restricted. The slot
determines allowable draft and waiting `w_tau`. Require a current slot with
known date/time, tide type, datum, source and verification state.

**C6 — Laycan**

Compute `ETA` from the sourced sailing distance and vessel speed, then require:

`L_c <= ETA + w_tau <= U_c`

The Action Plan specifically warns that existing lane distances are proxies
(§3.1, p. 4); a proxy must remain labelled and cannot be passed off as an
observed navigation distance.

**C7 — Expected demurrage**

For each complete scenario:

`e_c,s >= W_p,s + w_tau + discharge_days_c,p,b - LT_p,b`

`e_c,s >= 0`

When the objective minimizes nonnegative demurrage cost, this excess equals
the positive laytime overrun. Require sourced wait, discharge rate, laytime,
demurrage amount and currency/unit.

**C8 — Berth/commodity compatibility**

Only assign a commodity to a berth whose sourced terminal/berth permission
matches. For example, the S3 coking-coal test must distinguish compatible
mechanized/manual berth records as the case specifies.

**C9 — Transshipment routing**

Transshipment is through a sourced deep-water port (Dhamra is the Plan's
example), with the additional coastal/barge leg, cost, delay, capacity and
loss represented. Missing Dhamra berth/service data blocks this alternative;
do not manufacture a Dhamra record.

## Stochastic approximation and booking choice

The Action Plan assigns Q10/Q50/Q90 scenario weights `0.3/0.4/0.3`
(§§1.3, 5.1, 6.6, pp. 3, 6, 9); the sum is `1.0`. This is a discrete
three-point approximation. It does not imply the exact forecast has a
statistically established mean, nor that a value labelled Q10/Q50/Q90 has
those scenario probabilities by itself.

Crossing these rate scenarios with normal/moderate/severe congestion scenarios
requires a complete port-specific congestion distribution and joint weights.
The source does not specify whether freight and congestion are independent.
Do not calculate a product distribution or expected cost until that dependence
policy is approved. S5 supplies only one Paradip condition (>5 days at 15%);
it is not a complete distribution.

For `beta=30` or `60`, use only an exact supported route/vessel/commodity
forecast at that horizon. For `beta=0`, use an approved current booking rate.
The Plan's `P(rate falls)` is calculated from the approved discrete forecast
scenarios relative to that current rate, not inferred from quantile labels.
No Capesize-Haldia forecast is supported by the frozen model; do not generate
one or map another route to Haldia without an approved explicit rule.

## Independent oracle and acceptance

The brute-force oracle must independently enumerate every feasible option
for bounded scenarios, independently recompute cost, and compare the selected
MILP objective and assignment. It must not call MILP constraint or objective
helpers. Independently validate every returned physical constraint.

Source scenarios S1-S10 and their missing fields are listed in
[REQUIREMENTS_TRACEABILITY.md](REQUIREMENTS_TRACEABILITY.md) and
`config/sprint3/acceptance_scenarios.toml`. Official S1-S10 inputs remain
incomplete and no scenario is marked passed by the Phase 4 synthetic tests.

## Phase 4 implemented deterministic direct subset

The current solver handles one cargo request and a finite list of direct
vessel/port/berth/tide candidate plans. It rechecks Phase 3 physical
feasibility and computes each plan's explicit direct cost before building:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

There is one binary per physically feasible candidate with a complete
candidate-specific cost breakdown. A missing cost schedule is never assigned
zero. SCIP status, objective/bound/gap, exact candidate counts, rejection
reasons, line costs, source provenance and numerical ties are returned
explicitly. Equivalent optima are resolved by lexicographically smallest
candidate ID; no artificial perturbation is added to the objective. Bounded
instances are checked by a separate exhaustive oracle that independently
re-evaluates physical feasibility and direct cost.

This subset uses direct deterministic rates only. It does not implement the
full scenario-weighted objective above: Q10/Q50/Q90, congestion, joint
probabilities, booking timing, laycan/ETA, tide-slot optimization, lighterage,
transshipment, B0/B1 comparison and S1-S10 acceptance remain unimplemented or
unrun. Synthetic test rates cannot support operational decisions.

## Phase 5 implemented complete-plan selector

Phase 5 extends the deterministic selector to a finite set of fully described
direct, lighterage and two-leg transshipment plans. Each plan is evaluated
before the solver call, including physical feasibility, any required tide
slot, transfer service, cargo conservation and complete scoped costs. The
selector uses one binary per eligible plan and exactly one selected plan:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

Tide timing uses the supplied estimated arrival `A`, slot `[S,E]`, transit
duration `T`, handling duration `H`, and deadline `D`:

```text
entry       = max(A, S)
transit_end = entry + T
delivery    = transit_end + H
waiting     = max(0, entry - A)
```

The candidate is time-feasible only if arrival belongs to its requested
arrival window, arrival is no later than slot close, transit ends within the
slot, and delivery meets the deadline. Waiting cost is `waiting_hours / 24`
times an explicit currency/day waiting rate. Demurrage is independently
calculated from explicit laytime, prior counted hours and whether waiting
counts toward laytime. Missing contractual inputs or required rates block
the cost.

Lighterage evaluates one mother-vessel intake at the most restrictive
source-backed draft, then requires explicit retained and lightered cargo
legs. Transshipment is limited to two connected legs through one declared
hub. Its onward departure must follow first-leg arrival, unloading, service
transfer duration, storage and second-leg loading. Both alternatives require
source-qualified service capacity, throughput, availability, commodity
permission, transfer loss and complete costs. Multiple lighterage voyages,
lossy delivery of the full request, and implicit route splitting are not
accepted.

The independent transportation oracle enumerates the bounded complete-plan
list and recalculates physical feasibility, tide schedule, transfer timing,
cargo conservation and cost lines. SCIP/oracle agreement verifies only those
supplied plans; it does not prove source truth or operational suitability.

This remains a complete-plan selector, not the full multi-cargo C1-C9 MILP.
It does not generate routes, slots or transfer choices; integrate forecasts,
congestion or joint probabilities; optimize booking time or laycan; or run
B0/B1 baselines. All Phase 5 fixture values are synthetic, and S1-S10 remain
unrun.

## Phase 6 frozen-forecast deterministic objective

Phase 6 consumes the existing frozen Capesize-inclusive point-in-time forecast
distribution only for eligible exact route/vessel/commodity tuples. The
selected deterministic freight rate is calibrated? The median is
`q50_pred = q50`; Q10 and Q90 used in reporting are calibrated:

```text
R_v,c = Q50 USD/DMT
F_v,c = Q50 * DMT_c
```

For WMT cargo:

```text
DMT_c = WMT_c * (1 - M_c / 100)
```

The moisture fraction is mandatory for conversion. The direct objective uses
the resulting Q50 freight charge plus the candidate's unchanged port,
handling, waiting, demurrage and other explicit direct costs:

```text
min sum_i C_i^Q50 x_i
subject to sum_i x_i = 1
```

For transportation plans, every shipping leg with a supported exact forecast
can receive its own Q50 freight charge. Unsupported legs require a separate
provenance-labelled rate or exclude the candidate. No forecast is fabricated
for a Panamax, Capesize, commodity or route that is absent from the 12-tuple
support matrix.

Q10/Q50/Q90 cost breakdowns are retained as illustrative freight-rate
scenarios. They are not statistically calibrated portfolio intervals and must
not be combined with a congestion distribution until a complete joint policy
is approved. Q50 is the frozen model median, not an expected value.

## Phase 7 implementation boundary

The implementation evaluates supplied complete plans with one binary variable
per plan and minimizes the weighted sum of scenario total costs. It returns
expected, extremal and variance-style risk metrics from the actual discrete
distribution. Freight/congestion independence is explicit and operational
mode does not invent a dependence policy. Congestion values remain incomplete
unless explicitly supplied in synthetic development fixtures.

## Phase 7.5 correctness boundary

Expected cost is accepted only when it equals the independent weighted sum of
scenario component totals. Any positive-probability infeasible scenario excludes
the candidate. Booking offset is a first-stage schedule transformation, not a
label on an unchanged ETA. The implementation remains a bounded complete-plan
selector and not a global multi-cargo recourse MILP.
