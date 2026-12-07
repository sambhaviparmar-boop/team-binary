# Demurrage dataset analysis

**PASS: structural validation and implied-rate calculation. BLOCKED: contract or congestion calibration.**

The source contains 2,500 rows × 7 columns. All 2,500 demurrage IDs and 2,500 voyage
IDs are unique and match their supplied identifier patterns. Zero exact duplicates,
missing cells, nonfinite or negative duration/cost values, unrecognized charter
labels, invalid laycan flags, out-of-range dispute probabilities or zero-hours/
zero-cost inconsistencies were found. No rows were rejected.

For 1,823 positive-duration observations, the implied hourly rate is observed
USD divided by observed hours; the daily equivalent is 24 times the hourly
rate. The 677 zero-hour rows preserve null rates, not zero contractual rates.

| Charter label | Rows | Positive hours | Zero hours | Median implied USD/day | High IQR flags |
|---|---:|---:|---:|---:|---:|
| Overall | 2,500 | 1,823 | 677 | 84,613 | 36 |
| COA | 654 | 485 | 169 | 87,415 | 10 |
| Spot | 628 | 458 | 170 | 82,723 | 5 |
| Time charter | 606 | 442 | 164 | 83,778 | 11 |
| Voyage charter | 612 | 438 | 174 | 82,713 | 10 |

Overall minimum **USD 21,479/day**, mean **USD 96,219/day**, 95th percentile
**USD 192,296/day**, and maximum **USD 276,711/day**. The 1.5× overall IQR fences
are −33,678.57 and 218,394.81 USD/day; all 36 flagged records lie above the
upper fence and remain in the data. These figures exceed the prior illustrative
20,000–40,000 USD/day review range at much of the distribution. That range is
not a market benchmark. Short recorded durations, aggregation, adjustments,
currency/basis errors or heterogeneous commercial terms could affect ratios;
none can be confirmed without documentation. Charter labels alone do not prove
which agreement provisions or settlement basis apply.

No independent voyage table was found: the raw demurrage file is the only
source CSV in the scanned collection, forecasting and config directories with
a `voyage_id` column. Related data must provide matching identifiers, vessel
IMO and class, port/berth and voyage dates, congestion/waiting and loading/
unloading time, and contractual laytime. The existing calculator also needs
the contractual rate and currency/unit, counted time, permitted laytime,
waiting/unloading inclusion rules and exclusions; additional terms such as
despatch or allocation of fees need separate evidence where applicable.
Demurrage hours are neither total waiting time nor a congestion-delay proxy.
Demurrage occurrence does not estimate congestion probabilities.

Original publisher, source/receipt date, license and commercial coverage are
unknown. This is unverified research only. The [demo output](regression_logs/demurrage_demo.log)
uses the explicitly selected record with synthetic counted time (3.5 days)
and allowed laytime (2 days). It does not modify operational configuration.
