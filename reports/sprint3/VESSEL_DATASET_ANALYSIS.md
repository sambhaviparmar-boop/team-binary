# Vessel dataset analysis

**PASS: structural validation and research screening. BLOCKED: operational vessel qualification.**

The source contains 68,337 rows and 91 columns, with 68,337 distinct IMO strings,
zero exact duplicates and zero failed seven-digit IMO format/checksum checks.
A valid check digit does not authenticate the vessel, its status or its particulars.
The normalized dry-bulk cohort is 11,794 bulk carriers plus 107 self-discharging
bulk carriers. Mixed bulk/oil carriers and the ambiguous label `Bulker` were not
included. Other ship types remain untouched in the raw CSV.

| Original field (11,901 dry-bulk rows) | Positive |
|---|---:|
| `deadweight` | 3,045 |
| `length` | 3,020 |
| `beam` | 3,020 |
| `ship_draught` | 2,666 |
| All four | 2,622 |

After screening, 11,727 rows remain and 174 are quarantined; 2,530 of the screened
rows still have all four original physical fields positive. This is **not** a
count of source-verified specifications. No record qualifies as a solver vessel.

## Provenance and conflicting fields

Source labels include `eu_mrv`, `intertanko`, `imo_vessel_codes`, `marine_vessels`,
`noaa_ais` and `registry` (in a GFW-labelled field). These describe field-level
attribution, not verified lineage for the compiled snapshot. Source observation
dates span 2018-12-31 through 2026-10-01 where populated; first and last observation
are each missing on 41,391 rows. Extraction/collection date for the compiled file,
receipt date, publisher, license and source-unit documentation were not established.

Both raw and alternate length/beam values are retained. Only explicit `_m` fields
populate the correspondingly named research columns; they are not certified
measurements or verified LOA. The `ship_draught` field stays as a raw value:
its units and loading basis are unconfirmed, so `recorded_draft_m` stays null.
The research DWT classification provisionally interprets the magnitude in tonnes;
gross and net tonnage are separately profiled and not used to infer mass or capacity.
All 91 fields—including observation dates, local/public/GFW fields, ranges, missing
counts and conflict flags—are inventoried in the [validation JSON](DATASET_VALIDATION_RESULTS.json).

| Example | Evidence | Screen result |
|---|---|---|
| IMO 9233923 | `ship_draught=17622` | Quarantined; not divided by 1,000 |
| IMO 9100097 | `beam=1` | Quarantined; no fallback beam invented |
| IMO 7716153 | `length=17`, `beam=5` | Quarantined; both lie outside research screening bounds |
| IMO 1185687 | `year_built=2029` | Quarantined as future-built relative to the fixed 2026 screening year; operational status unknown |

The configurable screen is an anomaly detector, not a vessel design envelope.
Compared alternatives differed by more than the allowed 1 raw-unit tolerance
for 18 length records and 7 beam records; source/measurement/scale differences
could not be distinguished from the file alone. In the dry-bulk cohort, 1,228
rows carry at least one source conflict flag; 145 were quarantined for flags
affecting physical or classification fields. Rejection reason counts can overlap.

## Derived DWT bands

The definitions follow the Action Plan §6.3 as transcribed in the
[vessel configuration](../../config/sprint3/vessel_specs.toml). The typical
laden-draft notes (10–12.8 m combined, 12–14.5 m Panamax, 16–18 m Capesize)
are not vessel-level thresholds and are not compared against an unknown
recorded load condition. The plan does not provide separate Handymax and
Supramax boundaries. Research bands are 35,000–<60,000 combined,
60,000–80,000 Panamax, and 120,000–200,000 Capesize; other DWT values stay
outside supported bands and missing DWT stays missing.

| Research band | Screened | Rejected | Source conflict | DWT min / median / max |
|---|---:|---:|---:|---|
| Capesize | 346 | 24 | 67 | 122,259 / 175,588 / 194,468 |
| Panamax | 504 | 11 | 100 | 60,158 / 74,421 / 79,964 |
| Handymax/Supramax, combined | 908 | 56 | 203 | 35,000 / 52,012 / 59,960 |
| Outside supported bands | 1,140 | 56 | 239 | 847 / 30,694.5 / 290,793 |
| Missing DWT | 8,829 | 27 | 619 | — |

Conflict counts include rejected as well as screened rows. In screened rows,
raw length, beam and draft are missing respectively on 8,874, 8,874 and 9,153
rows; alternate-only dimensions remain distinguishable from original fields.

The [class summary](../../Data%20Collection/03_Processed_Data/Sprint3/vessel_class_summary.csv)
reports minimum, quartiles, mean, p95 and maximum for DWT and dimensions, plus
missing counts, rejections and source conflicts. No physical load limit or usable
capacity was derived from DWT; light draft, laden draft and usable capacity are
null throughout. Verified beam, LOA, DWT and speed are also unavailable.
