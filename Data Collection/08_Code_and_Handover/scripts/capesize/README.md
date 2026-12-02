# Capesize research dataset

The original eight scenarios cover Handymax, Supramax and Panamax. The additional four give Sprint 1 and Sprint 2 a Capesize benchmark for future vessel comparisons. The benchmark contains 7,304 daily records from 2021 through 2025. Both sources use synthetic freight rates in USD/DMT and the same synthetic daily BDI and BPI values. BCI is outside the feature contract.

| Destination | Commodity | Equilibrium anchor (USD/DMT) | Distance proxy (NM) | Lane |
|---|---|---:|---:|---|
| Paradip | Thermal coal | 18.00 | 4,885 | HAY-PAR-THERMAL-CAPE |
| Paradip | Coking coal | 20.00 | 4,885 | HAY-PAR-COKING-CAPE |
| Visakhapatnam | Thermal coal | 17.50 | 4,989 | HAY-VIZ-THERMAL-CAPE |
| Visakhapatnam | Coking coal | 19.50 | 4,989 | HAY-VIZ-COKING-CAPE |

Each scenario assumes a 150,000 DWT vessel and a 120,000-tonne commercial cargo (80% of nominal DWT). No Haldia Capesize scenario is included.

## Anchor review

The earlier draft used 11.50 and 12.00 USD/DMT for Paradip and left Vizag unset. The four requested anchors were adopted as prior assumptions. They are about 80–82% of the corresponding 2021–2023 synthetic Panamax means. The 2025 Baltic C5 report gives a separate Australian iron ore benchmark of roughly USD 10–11 per metric tonne in one week. Differences in port pair, cargo, unit basis and parcel size limit its use as a comparand. [Baltic Exchange Week 24 report](https://www.balticexchange.com/en/data-services/WeeklyRoundup/dry/news/2025/bulk-report-week-24.html)

At 12 knots the 4,885–4,989 NM proxies imply roughly 17 days laden. An illustrative 37–39 day cycle including a similar ballast leg and port time, with assumed hire of USD 20,000–35,000/day, sea consumption of 43 tonnes/day at USD 500–700/tonne and USD 200,000–450,000 in port and other costs, gives a rough USD 14–24 per tonne at 120,000 dry tonnes. This sensitivity check assumes a fully costed round voyage and zero moisture for the denominator. Actual routing, fuel, hire, costs, dry cargo quantity and ballast positioning remain unverified. The half-dollar Vizag discount and USD 2 coking premium are scenario assumptions without verified cost attribution. The Baltic benchmark vessel's consumption is a reference for the example, and its particulars differ from the assumed research vessel. [Baltic Exchange Guide to Market Benchmarks](https://www.balticexchange.com/content/dam/balticexchange/consumer/documents/data-services-/documents-/ocean-bulk/GMB.pdf)

## Operational scope

Paradip's thermal coal berths have a published 14.5 m baseline and 300 m LOA. Higher draft is subject to the terminal's operating conditions. The New Coal Import Berth publishes 16 m during high tide and 300 m LOA. Visakhapatnam's VGCB publishes 18.1 m draft and 300 m LOA. Its stated design capacity is 200,000 DWT. Hay Point capability depends on the assigned coal terminal and berth. The source material describes published facilities and circulars, with limited evidence of the restrictions in force on each day in 2021–2025. Vessel hydrostatics, arrival draft at 120,000 tonnes, under-keel clearance, tides, berth windows and specific terminal acceptance were not verified. All four lanes are conditional research candidates. [Paradip Port Authority](https://paradipport.gov.in/berth-specifications/) · [Visakhapatnam Port Authority](https://vizagport.com/Template/navigateTemplate/gnt/QmVydGhz) · [VGCB operator](https://www.youtube.com/watch?v=LyOHTJRfwHw) · [North Queensland Bulk Ports](https://nqbp.com.au/trade/berths-and-wharf-capability)

## Generation and validation

Log rates revert to the scenario anchor plus a calendar-year sine with amplitude 0.066. Persistence on the previous day's deviation is 0.98. Shared daily BDI and BPI log returns enter with coefficients 0.022209 and 0.004902, based on synthetic Panamax training data. Scenario streams use seed 42, Gaussian noise with standard deviation 0.018, and signed 0.05 shocks with probability 0.015. Parameters were fixed before validation. The extreme flag uses per-scenario daily log returns and three robust standard deviations, with the first day marked false. This full-series flag is descriptive metadata and is excluded from forecasting features.

From this directory, validate the existing research snapshot:

```powershell
python validate_capesize_data.py
```

When reproducing generation, use the versions in the manifest and a new temporary destination:

```powershell
$replay = Join-Path $env:TEMP ("freightiq-generation-" + [guid]::NewGuid().ToString("N"))
python generate_capesize_data.py --generate --output-dir "$replay"
python validate_capesize_data.py --directory "$replay" --report
Get-FileHash "$replay/FreightIQ_Capesize_2021_2025_Synthetic.csv" -Algorithm SHA256
```

The generation manifest records the pinned canonical SHA-256, output checksum, algorithm, configuration and dependency versions. The existing output directory cannot be overwritten by the generator. The research CSV leaves source ID, lane ID and import timestamp blank. Use the dedicated transactional importer to resolve these fields when applying the research snapshot to a database.

[Generation manifest](generation_manifest.json) · [Validation report](validation_report.md) · [Rate history](validation_rate_history.png) · [Distribution and seasonality](validation_distribution_seasonality.png) · [Integration report](../../../../CAPESIZE_INTEGRATION_REPORT.md)
