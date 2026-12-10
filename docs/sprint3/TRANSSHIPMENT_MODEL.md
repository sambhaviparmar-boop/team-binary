# Sprint 3 Transshipment Model

## Scope

`optimization/transfer_optimizer.py::evaluate_transshipment` evaluates one
explicit two-leg route through one declared intermediate port. It is not a
route finder or fleet scheduler. Exactly two shipping legs are supported;
additional voyages, multiple hubs, cargo splitting and implicit rerouting are
unsupported.

## Route, quantity and time requirements

The first leg must connect the requested origin to the intermediate port;
the second must connect that port to the requested destination. A
source-qualified transshipment service must identify the same origin, hub and
destination. Both explicit leg quantities must equal the complete cargo
quantity in a compatible weight basis.

The service must be available, effective, commodity-compatible, and include
capacity, throughput, delay, loss and required cost data. Transfer duration is
calculated as:

```text
transfer_hours = service_delay_hours
               + cargo_WMT / throughput_WMT_per_day * 24
```

The second departure must be no earlier than:

```text
first_arrival
+ first_leg_unloading
+ transfer_hours
+ explicit_storage_hours
+ second_leg_loading
```

Each endpoint is independently checked for physical constraints and its
required tide-window decision. The independent oracle repeats route,
capacity, timing, cargo conservation, tide and cost checks rather than
trusting the evaluator's feasibility status.

## Costs and cargo loss

The cost breakdown combines both leg costs, required tide waiting/demurrage,
service transfer costs and explicit storage costs. Positive transfer duration
requires a transfer/handling rate; positive storage duration requires a
storage rate. Costs retain scope, unit, currency and provenance. Any transfer
loss that prevents delivery of the full requested amount makes the plan
infeasible.

## Limitations

The implementation does not model port terminal handling capacity,
containerized or multi-stage handling, transfer cargo inventory states,
capacity batching, barge/vessel interactions beyond declared constraints,
weather or operational queues. All current test services, routes, port
identities and prices are synthetic; no Dhamra berth or commercial
transshipment service is established. Official S1-S10 acceptance remains
unrun.
