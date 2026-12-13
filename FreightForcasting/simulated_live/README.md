# FreightIQ Phase 2 synthetic market extension

The v2 review release contains **4,068 synthetic freight observations** across **12 scenarios** and **339 complete daily dates** from 1 January through 5 December 2026. Its CSV has 21 columns. Every scenario contributes 339 rows. The two approved historical sources contain 21,912 observations, yielding 25,980 combined rows. The release has one BDI/BPI pair per date. Database-assigned IDs and ingestion timestamps are blank.

**The structure and replay checks pass. Statistical acceptance remains open.** The v2 candidate improved route, commodity and vessel spread fidelity. Seven original freight series still exceed the frozen lag-1 rate-level autocorrelation bands. The v1 candidate and its different findings are preserved. Both releases are synthetic research artifacts.

| Deliverable | Location relative to this directory |
|---|---|
| V2 specifications and historical boundary | [`specs/v2/simulation_config.json`](specs/v2/simulation_config.json) and [`specs/v2/boundary_manifest.json`](specs/v2/boundary_manifest.json) |
| V2 observation CSV, state and checksums | [`synthetic_freight_extension.csv`](../data/simulated_live/2026-12-05-v2/synthetic_freight_extension.csv), [`generator_checkpoint.json`](../data/simulated_live/2026-12-05-v2/generator_checkpoint.json), [`generation_manifest.json`](../data/simulated_live/2026-12-05-v2/generation_manifest.json) |
| V2 validation and historical comparison | [`validation_report.md`](../data/simulated_live/2026-12-05-v2/validation_report.md), [`statistical_comparison.json`](../data/simulated_live/2026-12-05-v2/statistical_comparison.json) |
| V2 plots | [Historical levels](../data/simulated_live/2026-12-05-v2/historical_vs_extension.png) and [continuity and returns](../data/simulated_live/2026-12-05-v2/continuity_and_returns.png) |
| V1 baseline trial and its artifact set | [`simulation_config.json`](simulation_config.json), [`boundary_manifest.json`](boundary_manifest.json), and [first release](../data/simulated_live/2026-12-05) |
| Predefined criteria and historical trial | [`VALIDATION_PROTOCOL.md`](VALIDATION_PROTOCOL.md) and [`historical_trial.py`](historical_trial.py) |
| Artifact integrity evidence | [`phase2_integrity.json`](../data/simulated_live/phase2_integrity.json) |

## Boundary and mathematical model

`historical.py` verifies both input hashes, the historical Capesize configuration hash, 12 exact combinations and contiguous 2021–2025 history. Its manifest records the inputs, all 12 December closes and assumed historical anchors, ports and distances, fixed extreme thresholds, scenario spreads, level and return correlations, fitted matrices and innovation-pool fingerprint. BDI closed at **1,511.9** and BPI at **1,559.5**. The profiles include return quantiles, 30-day rolling volatility, autocorrelation, monthly relative levels and extreme frequencies. The original eight-scenario generation code is unavailable. The legacy fit and the two-proxy fit are reconstructions from the observed synthetic histories.

Let `s(t) = [1, sin(2πφ), cos(2πφ)]`, where `φ` is the zero-based day of year divided by its year length. The two log proxy levels `p` use the least-squares seasonal coefficients `E` and the stable fitted joint lag matrix `A`.

```text
p(t) = E s(t) + A [p(t−1) − E s(t−1)] + e_market(t)
```

In v2, form an eight-dimensional state `x` for the original freight scenarios. Use log freight for thermal series. For each matched Panamax coking series use `log(log(coking_rate / thermal_rate))`. The historical premium is positive on every date for those two pairs. Exponentiating the premium component at decoding preserves that specific relationship. The simulation places no rank restriction on vessel classes. The seasonal equilibrium `G`, joint lag matrix `F`, and proxy-return exposures `B` are fitted on the fixed historical data.

```text
x(t) = G s(t) + F [x(t−1) − G s(t−1)] + B Δp(t) + e_freight(t)
```

V1 uses an individual lag and exposure fit for each original freight series. V2 uses the joint model to represent common low-frequency changes and the faster adjustment of route and commodity spreads. The v2 joint lag matrix has spectral radius **0.9984**. Estimated coefficients and both versions’ residual-pool fingerprints are embedded in their boundary manifests.

The proxy innovations and the legacy joint innovations share a seven-day block drawn from centered historical residuals. The freight innovation is `√0.9 × synchronized residual + √0.1 × independently drawn residual` on the same scenario or transformed-premium column. This is an explicit simulation assumption that retains most observed cross-sectional dependence. V2 rounds the centered historical innovation pool to 12 decimals before fingerprinting. The shared proxy shock flag is based on a historical 99th-percentile squared Mahalanobis score. The canonical stream contains no named or manually added stress event.

Capesize v2 uses the checked-in Capesize anchors, annual sine amplitude `0.066`, lag `0.98`, and proxy weights `0.022209` and `0.004902`. It uses independent Gaussian noise with standard deviation `0.018` plus a signed `0.05` shock with probability `0.015`, as in the historical generator. V1 estimates the Capesize innovations from the frozen history through the shared resampling scheme. Both versions start from the published December close and persist rates and proxies at six decimals. An `extreme_flag` is assigned using each scenario’s fixed historical median log return and `3 × 1.4826 × MAD` threshold. Later observations cannot change it.

The generator derives PCG64 seeds from SHA-256 of a canonical JSON tuple containing stream namespace, master seed, block-start or observation date, and stream name. Both versions retain seed **42** and the same joint-block stream namespace and date keys. Capesize v2 uses its own date/scenario streams for the documented innovation law. Checkpoints store the last date and the published proxy and freight levels. The day and stream keys determine the next draws, so recovery has no hidden RNG state. The CSV is UTF-8 with LF, matching the historical 21-column contract.

## Statistical findings

Both releases meet the December seam gate. In v2, the first proxy moves were −1.20% and +2.67% in log-return units, and every first-day freight move was within its own historical maximum. Daily, weekly and rolling volatility, all commodity comparisons, vessel-class spreads, and the shared proxy correlation passed the family checks. Two of 14 destination-spread checks remain outside their bands, below the family threshold. Four of 66 daily cross-scenario correlation comparisons and 37 of 168 monthly seasonality comparisons were outside their bands. The full comparison gives the counts and ranges for each check.

V2 corrected v1’s material destination and commodity spread deviations, while rate persistence remains material. Haldia Handymax thermal’s lag-1 autocorrelation is **0.99119** against the frozen **0.96904–0.98206** envelope. Its matched-window daily log-return standard deviation was **1.49%**, close to historical values of **1.51–1.79%**. Its within-window log-level standard deviation was **0.1179**, above the historical range **0.0624–0.0856**. A linear detrend still leaves lag-1 log autocorrelation of **0.98774**, compared with **0.96956–0.98047** in the historical windows. This points to unusually persistent multiweek level movement on the fixed draw. The joint system’s slow fitted mode and the small set of historical windows limit how confidently a single simulated year can match these envelopes. The seven breaches and one severe flag remain unresolved under the frozen protocol.

The justified design change is documented with a 2025 historical experiment. Future research can test a separately specified slow-factor or regime model with multiple historical holdouts before freezing any new version. The generated observations and acceptance bands should stay available for reproducible review. A statistical pass would assess resemblance to synthetic benchmark properties only.

## Run, resume, and backfill

From the repository root in PowerShell, use the project’s Python environment and the pinned NumPy runtime. The supplied release was produced with Python 3.13.7 and NumPy 2.4.1. Validation and plots use the existing Pandas and Matplotlib dependencies.

```powershell
$py = '.\.venv\Scripts\python.exe'
$spec = 'FreightForcasting/simulated_live/specs/v2'
$ledger = 'FreightForcasting/data/simulated_live/ledger'
$opts = @('--config', "$spec/simulation_config.json", '--boundary', "$spec/boundary_manifest.json", '--output-dir', $ledger)

# Start an operational review ledger or catch up to the latest completed day in Asia/Kolkata.
& $py -B -m FreightForcasting.simulated_live.generate_extension @opts

# Create a deterministic reference copy up to an inclusive cutoff in a new or existing ledger.
& $py -B -m FreightForcasting.simulated_live.generate_extension @opts --through 2026-12-05

# Advance to a particular day once it is complete. Earlier missing dates are filled first.
& $py -B -m FreightForcasting.simulated_live.generate_extension @opts --day 2026-12-05

# Check the ledger and regenerate the affected suffix in chronological order.
& $py -B -m FreightForcasting.simulated_live.generate_extension @opts --replay-from 2026-05-07

# Verify structure and publish statistical diagnostics for a specific year.
& $py -B -m FreightForcasting.simulated_live.validate_extension @opts --year 2026

& $py -B -m unittest discover -s FreightForcasting/simulated_live/tests -v
```

An identical rerun verifies the committed prefix; the repair command also compares regenerated rows with every surviving row. A smaller cutoff never truncates an existing ledger. On interruption, rerun the same command. If the CSV was published before its checkpoint, the generator verifies the committed prefix and then recomputes and compares the suffix. If a committed prefix has missing dates, replay can start at the verified historical boundary. A differing row, invalid checksum, foreign lineage or overlapping writer stops execution. The operating-system lock releases when the process exits. File replacements are atomic per file. The generation manifest checksums the CSV and checkpoint so readers can detect a publication in progress or a stale manifest. `validate_extension` exits `0` for a statistical pass or short window with valid structure, `1` for invalid inputs, and `2` for material statistical deviations.

Keep the dated release directories as reference snapshots. The local ledger writes an updated canonical CSV after each publication, so file I/O grows with the retained history. Phase 3 can replace that persistence step with a transactional append. Exact replay requires matching input and specification hashes and a compatible numeric runtime. A checkout whose reconstructed residual-pool hash differs fails explicitly.

## Verification results

All 21 unit tests passed. In a separate temporary-directory check on the full 339-day v2 release, a one-shot build, 37-day batches, and 339 separate daily writes produced byte-identical CSV, checkpoint and generation manifest files. Deleting 7 May and 19 August from the batched copy and replaying restored the same hashes. An identical rerun preserved them. The interruption test stopped execution after CSV publication and resumed from the prior committed checkpoint. Structural validation passed for both archived releases and reported the material statistical findings separately.

## Proposed Phase 3 handoff

Resolve or explicitly review the remaining persistence issue and select an approved generator release before the first append. Verify the reachable target on an isolated restore. Capture fresh counts and digests for both historical sources, resolve scenario keys to the existing lane IDs, and register a dedicated synthetic source for the approved lineage. Adapt the Capesize staging and conflict-check pattern. Require complete 12-row dates, validate deterministic record and scenario-date keys and shared proxies, append in a transaction, and verify both historical digests before commit. Confirm that identical replay inserts zero rows and a conflicting date rolls back the entire batch. The file checkpoint and manifest provide the lineage and recovery contract for that work.
