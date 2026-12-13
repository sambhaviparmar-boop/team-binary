# Phase 2.1 historical selection protocol

Keep the v1 and v2 configurations, validation bands and releases fixed. The current 2026 files are diagnostic inputs and are no longer untouched generator-validation samples. Fit and compare candidate dynamics on the two historical CSVs only. Use common random numbers across designs, with historical trial seeds 0–7 and the pre-existing release master seed 42. The 2026 comparison cutoff stays 5 December. Generate at most one new 2026 release, after selecting and freezing its configuration and boundary.

The original eight freight series have one dominant slow joint mode. Investigate two alternatives that separate the common log freight level (mean of the six legacy thermal log rates) from route, vessel and commodity contrasts. Estimate its sine and cosine with historical year fixed effects. Use the most recent completed training year's fitted intercept as the starting equilibrium regime. This is fixed for the entire generated path. Estimate common mean reversion either by one-day regression on the de-seasonalized within-year residual or by the ratio of the within-year 90-day and 30-day residual second moments. Preserve the legacy contrasts, historical proxy factor exposures, seven-day innovation blocks, empirical cross-residual covariance, Capesize dynamics and publication rules. Fit and subtract historical year intercept effects when estimating the new innovations. The fit does not assign new regime changes to the release path.

Run expanding folds for 2023, 2024 and 2025 with training through the preceding December and score 1 January to 5 December against the corresponding historical synthetic outcome. Compare v2 and both refinements across the fixed trial seed panel. Select the eligible alternative with the smallest median absolute legacy lag-1 raw-level autocorrelation error. Eligibility requires a lower pooled median and lower within-fold median in at least two of three folds. A median guardrail fails if degradation exceeds both 25% of v2's median error and the tolerance in the table. The tolerances are screening floors in the reported units, established before running these folds. Require seam breaches across the paired trials to be no higher than v2. Folds with undefined or unstable parameters make a candidate ineligible. These are historical selection gates. The original release validation protocol remains the release acceptance gate.

| Historical guardrail error | Tolerance above v2 |
|---|---:|
| Destination, commodity, or vessel median spreads, separately | 0.25 USD/DMT |
| Daily or weekly return quantiles, separately and scaled by holdout return SD | 0.05 |
| Mean rolling 30-day volatility, absolute log ratio | 0.05 |
| Monthly relative log levels | 0.02 |
| Pairwise freight return correlations at 1, 7 or 30 days | 0.03 |
| Daily freight-to-proxy return correlations | 0.03 |
| Fixed-threshold extreme frequency | 0.005 |

For the persistence diagnosis, retain the matched-window min/max rule and report sensitivity of lagged correlations to log transformation and linear detrending. Report descriptive 95% resampling intervals for the lag-1 level correlation using 1,000 resamples of moving 28-day and 56-day blocks of **existing adjacent pairs**. Use the same indices across the 14 series within a resample and avoid artificial cross-block price jumps. Report historical annual ranges and release intervals separately. The resampling estimates are conditional on each window and block size and do not resolve between-year regime variation or multiplicity. Use the discrepancy evidence to propose a separate acceptance-method review without changing the original gate. [Künsch, The Jackknife and the Bootstrap for General Stationary Observations](https://doi.org/10.1214/aos/1176347265)
