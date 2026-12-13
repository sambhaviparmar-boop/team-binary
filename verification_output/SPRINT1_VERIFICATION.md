# FreightIQ Sprint 1 Verification

Status: **PASS with the documented official-index limitation.**

## Environment

- macOS 26.7.1; Command Line Tools installed.
- Git PASS: branch `main`, commit `240b7b18e3f8b0e8056a53b9c677e95fa249d7a2`.
- Exact requirements installed in Python 3.13.17 `.venv`; `pip check` passed.
- Isolated database: `freightiq-verification-db`, port `55433`, volume `freightiq_verification_pgdata`.
- The unrelated `sagarsetu` services and port-5433 FreightIQ volume were not modified.

## Database checks

| Check | Result |
|---|---|
| Canonical freight rows | PASS — 14,608 |
| Independent CSV/database primary-key comparison | PASS — all 14,608 keys match |
| Rates, dates, routes, vessels, commodities, proxies and provenance | PASS — semantic values match |
| Fresh metadata differences | PASS/EXPECTED — allocated lane IDs, importer provenance wrapper and `imported_at` |
| Original baseline fingerprint | PASS — `7996cb688ee166ddaf6054774b80835d` |
| Capesize append | PASS — 7,304 rows inserted |
| Capesize repeat import | PASS — 0 rows inserted |
| Total freight rows | PASS — 21,912 |
| Scenarios | PASS — 12 |
| Duplicate records | PASS — 0 |
| Freight foreign-key orphans | PASS — 0 |
| Nonpositive rates | PASS — 0 |
| Required destinations | PASS — 3 |
| Official observed BDI/BCI/BPI | BLOCKED — 0 approved observed rows; no data fabricated |

The 55433 read-only validator completed with 21,912 rows and 12 scenarios. The blocked official-index check is an existing data limitation, not an installation error.

Historical evidence remains in [read_only_database_snapshot.txt](../Data%20Collection/07_Test_Evidence/read_only_database_snapshot.txt) and [database_validation_latest.txt](../Data%20Collection/07_Test_Evidence/database_validation_latest.txt).
