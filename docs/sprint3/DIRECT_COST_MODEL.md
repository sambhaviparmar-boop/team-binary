# Sprint 3 Deterministic Direct Cost Model

## Status and scope

This implementation calculates one direct candidate's transparent deterministic
cost for bounded development cases. It does not calculate forecast scenario
expectations, lighterage/transshipment costs, a route/booking decision, or
commercially valid prices. Rates in the demonstration and tests are synthetic.
The source Action Plan remains a draft and its `[Verify]` values are not
operational inputs.

Implementation: [`optimization/cost_calculator.py`](../../optimization/cost_calculator.py)
and typed inputs/results in [`optimization/schemas.py`](../../optimization/schemas.py).

## Formula

For each supplied rate line `j`:

```text
cost_j = rate_j * billable_quantity_j
direct_total = sum(cost_j)
```

The candidate cost schedule must explicitly provide all five categories:

| Cost code | Required rate basis | Billable quantity |
|---|---|---|
| `freight` | `<currency>/DMT` | Dry metric tonnes |
| `port_charge` | `<currency>/call` or `<currency>/voyage` | One call/voyage |
| `handling` | `<currency>/WMT`, `<currency>/DMT`, or `<currency>/tonne` with explicit WMT/DMT basis | Explicit cargo basis |
| `waiting` | `<currency>/day` | Explicit waiting days |
| `demurrage` | `<currency>/day` | Explicit demurrage days |

An explicitly supplied zero rate or zero days is valid; omission is not zero.
Other supported direct additions are port dues, bunker, vessel hire, voyage and
other charges. Rates with a daily quantity require the corresponding explicit
quantity. Non-cargo `USD/tonne` charges require a cargo quantity basis if they
are intended to be cargo-linked; fuel quantities are not inferred.

## WMT/DMT and freight

Vessel capacity and draft use wet tonnes, while freight is charged per dry
tonne. With measured moisture `M` as a wet-mass percentage:

```text
DMT = WMT * (1 - M/100)
WMT = DMT / (1 - M/100)
```

The arithmetic rejects missing moisture whenever conversion is required. A
DMT-only schedule can be calculated for a DMT cargo without inferring WMT;
physical feasibility may still be blocked if the vessel intake check needs a
wet mass. The `CostBreakdown` preserves original basis and quantity, converted
WMT/DMT where known, moisture, currency, rate units and line provenance.

## Inclusion and double counting

`bunker` and `vessel_hire` records must state whether the freight rate already
includes the charge. An included charge remains visible in the breakdown with
zero incremental amount. An `other` charge also requires an explicit
inclusion flag. No price is inferred, and no currency conversion is performed.

## Rejection behavior

Missing required codes, missing billable quantities, missing required moisture,
unsupported codes/units, duplicate codes and currency mismatch are errors or
explicit candidate cost-data rejections. The solver does not turn them into a
zero-cost candidate. Numerical inputs must be finite and nonnegative.

## Dependencies and verification

No new package is used. Calculations rely on Python's standard library and the
existing typed WMT/DMT conversion interface. Tests hand-calculate
WMT-to-DMT freight, verify explicit zero versus missing charges, test included
bunker behavior, and ensure the direct result preserves its decomposition.
The oracle independently recomputes candidate costs without calling this
module.

## Limitations

- No verified port, handling, waiting, demurrage, bunker or vessel-hire rates
  have been supplied.
- These deterministic charges are not the Action Plan's stochastic
  expected-cost formulation.
- No FX conversion, tax, laytime derivation, or tariff effective-date joining
  is inferred.
- Synthetic rates are test-only and cannot support an operational booking or
  savings claim.
