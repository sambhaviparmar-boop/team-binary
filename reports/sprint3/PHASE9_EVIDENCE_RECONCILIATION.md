# Phase 9 Evidence Reconciliation

The `USD 980,000` FreightIQ value in the original Phase 9 baseline demo was
manually supplied in `validation/sprint3/baseline_comparison_demo.py`. It was
not produced by the stochastic/transportation SCIP solver and was not
independently recalculated from complete transportation inputs.

The resulting `4.8913%` figure is therefore illustrative arithmetic only.
It must not be described as verified optimizer performance or real-world
savings. The actual reproducible deterministic demonstration selects a
Supramax candidate at USD 900,540 and is independently oracle-verified.

## Corrected model checksum

`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`

The calibration metadata references this exact digest. Git HEAD contains no
diff for the model or protected requirements/notebook artifacts.
