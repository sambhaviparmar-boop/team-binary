# Joint Scenario Generation

Freight is approximated by calibrated Q10, Q50 and Q90 with weights 0.30,
0.40 and 0.30. These are an explicit three-point approximation, not a
statistical mean of the LightGBM distribution.

Where independence is explicitly configured, joint weights are the Cartesian
product of freight and congestion probabilities. Supplied joint distributions
are accepted only under `supplied_joint` provenance. Operational mode does not
assume independence.
