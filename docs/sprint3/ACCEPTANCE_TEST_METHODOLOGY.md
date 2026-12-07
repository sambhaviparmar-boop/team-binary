# Acceptance Test Methodology

Official S1-S10 definitions remain unchanged. Synthetic fixtures use only
explicitly labelled test values and are isolated from operational
configuration.

Each scenario is executed through:

1. Fixture loading and checksum.
2. Bounded complete-candidate generation.
3. Physical and temporal validation.
4. Freight/congestion scenario generation.
5. Expected-cost calculation.
6. SCIP selection.
7. Independent exhaustive verification.
8. Frozen expected-business-behaviour comparison.

A synthetic PASS establishes software behavior only. It does not establish
formal Sprint 3 acceptance or operational readiness. An infeasible outcome is
PASS only when the scenario's approved business outcome is infeasible and the
solver/oracle return reasoned rejection.
