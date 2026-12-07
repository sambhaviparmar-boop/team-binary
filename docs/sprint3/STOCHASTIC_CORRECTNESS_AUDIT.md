# Stochastic Correctness Audit

## PASS findings

- Frozen forecast adapters retain exact 30/60 horizons and ordered USD/DMT quantiles.
- Freight weights are fixed at 0.30/0.40/0.30 and validated.
- Joint independent probabilities are calculated as freight probability times congestion probability.
- Supplied joint probabilities validate against both freight and congestion marginals.
- Demurrage is recomputed within each scenario.
- Positive-probability infeasible scenarios exclude a stochastic candidate.
- The solver uses one binary variable per complete candidate and cannot switch plans per scenario.
- The oracle independently recalculates joint weights and candidate component/expected cost consistency.
- Operational mode rejects synthetic stochastic candidates.
- Booking schedules now propagate booking, vessel availability, loading, laycan and ETA/deadline fields in a tested helper.

## FAIL findings corrected

- A candidate with forged expected freight, demurrage or total cost was previously eligible. The production solver and oracle now recompute weighted totals and reject inconsistencies.
- A candidate could have a positive-probability infeasible scenario and remain eligible. It is now excluded.
- Supplied joint distributions did not previously verify marginals. This is now validated.
- Booking offsets did not calculate derived dates. Schedule propagation is now implemented and tested.

## Remaining BLOCKED items

- No complete approved congestion distribution exists.
- No approved freight/congestion dependence policy exists for real decisions.
- Spot rates, laytime, demurrage tariffs, transfer rates and laycan data are missing.
- Multi-leg stochastic freight-rate dependence is not implemented as a calibrated joint model.
- Haldia/Dhamra/unsupported forecast mappings remain blocked.
- Candidate generation remains bounded by supplied complete plan IDs; it does not automatically enumerate every vessel/port/tide/booking combination.
