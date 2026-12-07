# Operational Data Verification Register

| Input | Classification | Verification state |
|---|---|---|
| Handymax/Supramax/Panamax/Capesize particulars | Synthetic | Not operational |
| Haldia/Paradip/Visakhapatnam/Dhamra port limits | Synthetic/research-stage | Missing verified dates |
| Sandheads and intermediate transfer capacity | Missing | No approved source |
| Berth commodity permissions | Synthetic/research-stage | Missing verified approvals |
| Tide allowable draft and UKC semantics | Partially implemented | Date-specific source missing |
| Port, handling, lighterage and transfer tariffs | Missing | No approved tariffs |
| Laytime and demurrage contracts | Missing | No approved terms |
| Congestion distributions | Missing | S5 is only a 15% stress condition |
| Freight/congestion dependence | Missing | Operational independence is not approved |
| Current spot rates | Missing | Model forecasts must not substitute |
| Laycan and delivery deadlines | Missing | Required schedule fixtures absent |
| Community BDI/BCI/BPI CSV | Community-derived/unverified | 771 CSV rows; 0 verified DB rows |
| Frozen Capesize model | Verified repository artifact | SHA-256 and calibration linked |

## Verified database index-ingestion command

Do not execute without explicit approval:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 \
  -c "\copy stage_indices (observation_date,index_code,value,unit,source,source_url,source_type,verification_status,aggregation_method) FROM '/tmp/weekly_indices_2021_2025.csv' WITH (FORMAT csv, HEADER true)" \
  -f "Data Collection/08_Code_and_Handover/scripts/ingest_weekly_indices.sql"
```

The source row and staging table must match the repository SQL. The command
uses no delete/reset and ON CONFLICT is used by the ingestion script.

## Sprint 3 closure supplement

The [closure decision](../../reports/sprint3/SPRINT3_CLOSURE_REPORT.md) and
[pending-task register](../../reports/sprint3/PENDING_TASK_REGISTER.csv) record
current statuses. Published [transfer charge components](../../reports/sprint3/LIGHTERAGE_DATASET_ANALYSIS.md)
and [Dhamra design references](../../reports/sprint3/DHAMRA_TRANSSHIPMENT_DATA_REPORT.md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.
