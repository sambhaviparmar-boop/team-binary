# Baseline Methodology

## Frozen policies

B0 uses the exact proposed policy: book at the decision-origin spot rate,
always Panamax, always Paradip, direct mode, offset zero, no tide or
lighterage optimization. It is infeasible if its fixed Panamax/Paradip choice
violates applicable synthetic constraints.

B1 uses the largest vessel class allowed by the supplied port draft, books
immediately, and uses lighterage only as the draft-violation rule requires.
It does not use future realized freight.

FreightIQ may optimize across supplied complete candidates. B0 and B1 costs
and FreightIQ costs are comparable only when the same cargo obligation,
cost basis, deadline and synthetic accounting convention apply.

All Phase 9 numbers are synthetic and indicative. Savings are arithmetic
comparisons only, not real-world commercial savings.

B1 still prefers the largest direct draft-compatible candidate. When there is
no direct candidate, an explicit, matching lighterage request may be evaluated
using the existing physical and transfer-cost checks. Its mother-leg spot rate
must match B1's immediate USD/DMT spot rate. An absent, infeasible or uncosted
transfer does not produce baseline savings.
