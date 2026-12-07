# Sprint 3 Vessel Constraint Model

## Scope and evidence boundary

`optimization/schemas.py`, `optimization/vessel_intake.py`, and
`optimization/constraints.py` provide typed vessel particulars and deterministic
physical screening. This is not the MILP cost optimizer. The linear draft
approximation follows Action Plan §6.4 (p. 8) and the limitations in
[MATHEMATICAL_FORMULATION.md](MATHEMATICAL_FORMULATION.md).

Repository class ranges are review-stage values marked `[Verify]`; they are not
individual vessel particulars. The synthetic vessels in
`tests/sprint3/fixtures/vessel_specs.toml` are isolated test inputs, not
operational records. DWT is not substituted for usable cargo capacity.

## Inputs and required evidence

`VesselSpec` preserves vessel ID/class, DWT, usable cargo capacity, LOA, beam,
light/laden draft, speed, optional class ranges, source provenance, verification
status, source tag and effective dates. Missing measurements are represented as
missing so the loader can retain source gaps; `require_physical_inputs()` and
candidate evaluation reject missing mandatory fields rather than supplying
defaults.

Operational screening requires verified provenance and effective dates covering
the evaluation date. Development screening accepts verified inputs or records
explicitly tagged `assumed` / `synthetic` / `synthetic_test_only`. Research and
review values are not accepted as synthetic test values.

## Capacity and draft equations

Usable capacity is the source-backed maximum cargo mass in **wet metric tonnes
(WMT)** at the vessel's stated loaded condition. Remaining capacity is:

```text
available_WMT = usable_capacity_WMT - already_loaded_WMT
```

The Action Plan's simplified linear intake rule is:

```text
Q_allowed = clip(
    Q_max * (D_allowed - D_light) / (D_laden - D_light),
    0,
    Q_max
)
```

The implementation returns an `IntakeEstimate` containing the physical-feasible
flag, maximum WMT, excess WMT and reason. If `D_allowed < D_light`, it returns
physically infeasible and no lighterage shortfall estimate; zero cargo must not
make the vessel appear physically able to call. At the light draft the formula
allows zero cargo. At or above laden draft it is clipped to usable capacity.

For `0 <= Q <= Q_max`, estimated loaded draft is the inverse linear relation:

```text
D_estimated = D_light + (Q / Q_max) * (D_laden - D_light)
```

The estimator rejects capacity extrapolation. These formulas are planning
approximations, not naval-architect calculations; hydrostatics or TPC curves are
preferred evidence for a production decision.

`assess_cargo_at_draft()` reports the amount above the draft-limited intake. It
does not authorize lighterage: a separately sourced transfer service, capacity,
compatibility, delay and cost are required in a later phase.

## Candidate checks

For each direct vessel/port/berth/tide candidate, the evaluator checks usable
capacity, draft-derived intake, actual vessel DWT against an explicit port DWT
limit when present, LOA, beam, commodity permissions and required berth type.
Margins use `allowed - actual`; equality is feasible. A missing limit or
permission is insufficient data, never an unlimited allowance.

Results carry `FeasibilityStatus`, constraint name, actual/allowed values, unit,
margin, reason and source reference. The candidate layer does not score costs,
pick a cheaper port, forecast freight, or mark S1-S10 accepted.

## Tests

`tests/sprint3/test_vessel_intake.py` uses hand-calculated full, partial,
draft-limited and excess cargo examples; checks below-light/above-laden limits,
zero/negative/non-finite values, missing capacity and measured moisture
conversion. `test_constraints.py` covers exact-limit equality, vessel/port
dimensions, DWT, cargo permission, missing berth/tide/moisture, unsupported
research records and expired data.
