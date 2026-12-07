# Final Blocker Register

| Blocker | Cause | Affected component | Resolution |
|---|---|---|---|
| S2 Dhamra/transshipment | Missing berth, route, cost, transfer and forecast inputs | S2, transshipment acceptance | Approve synthetic fixture or source-backed operational values |
| Community index database rows | CSV exists but verified DB has zero rows | Replay/provenance | Explicit approval and migration/load execution |
| Formal S1-S10 acceptance | Operational values and source approval missing | Acceptance gate | Supply approved fixtures and execute official cases |
| Operational congestion | No complete distribution or joint dependence policy | Stochastic optimization | Approve port/berth distributions and policy |
| Port tariffs/laytime | Missing verified commercial terms | Cost and demurrage | Supply effective-dated tariff and contract evidence |
| Real market replay | Database replay and realized rates incomplete | Phase 9 replay | Supply approved observed/realized data |
| Verified vessel particulars | Received and structurally screened; research DWT bands only, without certified LOA, beam, light/laden draft or usable cargo capacity | Operational vessel intake | Obtain effective-dated vessel evidence and approve it |
| Contractual demurrage and voyage context | Received and validated claim rows have implied rates only; no supported voyage join or laytime terms | Operational demurrage and congestion | Obtain charter terms and joinable voyage/port call records |
| Lighterage tariff | Neither supplied dataset contains lighterage tariffs | S1 operational transfer, baseline, cost model | Obtain source-verified service tariffs and operating conditions |
| Research staging deployment | Disposable FK, count and re-ingestion checks pass; no approval to apply to verified database | Database persistence | Approve target, migration and rollback before any writes |

## Closure update

Published Sandheads and Visakhapatnam charge components, and Dhamra indicative
berth dimensions, narrow the source gaps but do not authorize operational use.
The index load and migration sequence passed in a disposable database; neither
is approved for the verified database. See the [closure register](PENDING_TASK_REGISTER.csv)
for responsible roles and whether coding alone can close each item.
