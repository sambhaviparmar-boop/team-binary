# Sprint 3 Lighterage Model

## Scope

`optimization/transfer_optimizer.py::evaluate_lighterage` evaluates one
complete, pre-specified mother-vessel plus lighter-vessel alternative. It
does not discover services, schedule a fleet, split the operation into
multiple lighter voyages, or choose lighterage instead of direct shipping.
The deterministic plan selector compares only complete alternatives supplied
by its caller.

## Intake and cargo conservation

Convert requested cargo to WMT only when the declared basis and moisture
permit it. At the most restrictive sourced draft limit `D_allowed`, compute
the mother vessel's intake using the existing bounded linear draft
approximation:

```text
Q_retained = min(Q_requested_WMT, Qmax * (D_allowed - D_light) /
                                  (D_laden - D_light))
Q_lightered = Q_requested_WMT - Q_retained
Q_loss = Q_lightered * loss_percent / 100
Q_onward = Q_lightered - Q_loss
```

The mother-vessel leg quantity must equal `Q_retained`; the onward leg
quantity must equal `Q_onward`. A no-excess case is not represented as a
lighterage plan. If transfer loss leaves the requested cargo short, the
alternative is infeasible rather than silently treated as full delivery.
Usable capacity is not inferred from DWT.

## Service, legs and cost

A service must be explicitly identified as lighterage, match the declared
route, be available and effective on the evaluation date, allow the
commodity, and provide capacity, throughput, loss, delay and cost parameters.
Capacity shortfall is unsupported by this single-operation implementation;
it does not implicitly model repeated barge trips. Each leg is checked for
physical feasibility and any required tide decision. Required waiting costs
are included once per matched vessel/port/slot. Service cost must include an
appropriate transfer/handling/lighterage charge; positive duration requires a
rate, and missing rates are not converted to zero.

The transfer duration is:

```text
duration_hours = service_delay_hours
               + transferred_WMT / throughput_WMT_per_day * 24
```

The recorded result keeps retained, transferred, delivered and lost WMT,
post-draft estimate, duration, leg identities, cost lines and source
provenance.

## Limitations

This evaluates an explicit candidate, not operational dispatch. It does not
model barge capacity across multiple trips, fleet assignment, weather limits,
anchorage queues, loading sequence or transfer overlap. Current service
fixtures, port limits, costs and timestamps are synthetic development inputs.
No actual Sandheads service, capacity, tariff or schedule is available; no
production lighterage recommendation is supported.

Tests cover draft-limited intake, complete route/leg requirements, capacity
shortage, service availability/commodity, explicit loss, missing throughput
and costs, tide matching and oracle comparison. Official S1-S10 acceptance
remains unrun.
