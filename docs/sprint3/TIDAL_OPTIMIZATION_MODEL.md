# Sprint 3 Tide and Waiting Model

## Scope

`optimization/tide_optimizer.py` evaluates explicitly supplied, effective
tide-slot candidates. It computes a time-feasible entry, transit, handling,
waiting and delivery outcome, then checks vessel/port physical feasibility
against the slot's usable draft limit. It does not predict tides, create
windows, choose an arrival forecast, or optimize over a continuous schedule.

All timestamps must be timezone-aware and consistent with the named IANA
timezone. A tide record must identify its port, optional berth, source,
verification state, effective date, datum and draft-limit semantics. Tide
height is not vessel allowable draft. Channel depth can be adjusted only for
an explicit under-keel-clearance value; an allowable-draft value that omits
UKC is blocked until an explicit sourced adjustment is available.

## Schedule calculation

For estimated arrival `A`, slot start `S`, slot end `E`, transit duration
`T`, handling duration `H`, and deadline `D`:

```text
entry     = max(A, S)
transit_end = entry + T
delivery  = transit_end + H
waiting   = max(0, entry - A)
```

A slot is time-feasible only if arrival is within the request's arrival
window, arrival is no later than `E`, `transit_end <= E`, and `delivery <= D`.
The evaluator returns explicit `INFEASIBLE`, `INSUFFICIENT_DATA`, or
`UNSUPPORTED` outcomes rather than relaxing these conditions.

## Waiting and demurrage cost

Waiting is billed separately from demurrage. If waiting counts toward laytime:

```text
counted_hours = prior_counted_hours + waiting_hours
demurrage_days = max(0, counted_hours - laytime_hours) / 24
waiting_days = waiting_hours / 24
```

An explicit waiting charge is required when waiting is positive; an explicit
demurrage tariff and contract rule are required when demurrage is positive.
Both rates must use the requested currency per day and preserve provenance.
Missing laytime, prior counted time, the waiting-count policy, or a required
rate blocks the cost breakdown. A zero charge is not inferred from missing
data.

## Transfer integration

Each shipping leg at a tide-restricted endpoint must include a matching
evaluated waiting decision for the same vessel, port and slot. The decision's
estimated arrival must exactly match the leg's explicit arrival timestamp.
The complete-plan solver checks the selected plan's status and costs; the
independent oracle recalculates slot entry, transit, delivery, waiting and
waiting/demurrage charges from the stored input fields.

Lighterage evaluates a mother-vessel intake at the most restrictive
source-backed draft limit. It requires a distinct explicit onward lighter
cargo leg and evaluates each leg's required tide conditions. Transshipment
requires two connected legs and a hub transfer service; the second leg may
not depart until first-leg arrival, unloading, transfer, storage and
reloading have elapsed. See [LIGHTERAGE_MODEL.md](LIGHTERAGE_MODEL.md) and
[TRANSSHIPMENT_MODEL.md](TRANSSHIPMENT_MODEL.md).

## Limitations and evidence

This is a deterministic schedule evaluator, not a tide forecast, navigational
clearance system, or certified marine operating calculation. It assumes
provided transit/handling durations and a single selected window. It does not
derive ETA from route distance, optimize berth occupancy or model weather,
currents, pilotage, tidal prediction uncertainty, or concurrent vessel
traffic. The 7.8 m Haldia example and all current slots/rates are isolated
synthetic test inputs. No operational tide or cost record is asserted.

Focused tests cover waiting, spring/neap-style slots, timezone consistency,
window fit, deadline, draft/UKC semantics, missing contract terms and
independent schedule/cost checks. Official S1-S10 acceptance remains unrun.
