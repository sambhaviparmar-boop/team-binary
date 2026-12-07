# Congestion and Demurrage Model

Congestion scenarios are separate from tide waiting, sailing time and
unloading. Each applicable port/berth set has probability weights summing to
one. The repository has no calibrated congestion delay distribution.
S5's 15% >5-day condition remains a research/acceptance reference only.

Demurrage is recalculated by scenario:
`max(0, counted time - allowed laytime) * contractual demurrage rate`.
Waiting and unloading enter laytime only when the contract explicitly says so.
Waiting hire and demurrage are not both charged without a commercial
justification.
