# Sprint 3 approvals required — no changes executed

| Approval | Responsible role | Required action |
|---|---|---|
| Dhamra and Haldia/Sandheads operational fixtures | Port operations, procurement and mentor | Confirm dated constraints, transfer availability, booked route/capacity and full costs; approve synthetic fallback separately if desired. |
| Vessel, charter, congestion and licensing | Marine engineer, chartering, data owner | Supply authoritative particulars and load manuals, vessel/contract/event linkage, port-call histories and rights. Coding cannot reconstruct these. |
| Weekly indices deployment | Database owner and data steward | Approve below target, backup, unverified community classification, and expected +771 derived rows. |
| DDL and persistence | Database owner | Approve schema deployment separately; review production backup, schema permissions, canonical ID mapping and multi-leg persistence scope. |
| Formal acceptance | Mentor / acceptance owner | Confirm execution fixture scope and approve witnessed operational run after source gaps are closed. |
| Git publication | Repository owner | Review allowlist, licenses and PR scope; authorize staging/commit/push separately. |

## Proposed index deployment (not executed)

Read-only verification identified database `freightiq` in the existing `freightiq-verification-db` container, PostgreSQL port 5432 published on host port 55433. Current baseline: 21,912 freight and 1,263 BRENT observations, zero community index rows and no registered source. Never substitute a different host/database without review. Backup `data_sources` and `market_observations` plus a restore-tested full database backup in approved storage; record freight count and protected table fingerprints. Expect one new `derived` source and 257 records each for BCI, BDI and BPI.

Prepare a single psql input file by inserting the statement below **immediately after the existing BEGIN** in the checksummed index SQL, not by registering the source in a separate committed transaction. Use the existing CSV unchanged, staged to the loader's required path; confirm the host CSV hash is `1435c9abefccdf562438ea1b590448a8de0c1ed5bcd293344cbd4d6e37c84728`.

```sql
INSERT INTO data_sources
    (source_name, source_url, dataset_type, units, frequency, provenance_notes)
VALUES (
    'BDI BCI BPI weekly historical indices - community dataset',
    'https://github.com/yieldchaser/Shipping/tree/main/data/indices',
    'derived', 'index_points', 'weekly',
    'Community-maintained and unverified; not approved official Baltic Exchange data.'
)
ON CONFLICT (source_name, dataset_type) DO NOTHING;
```

After approval, using the existing configured database role (avoid echoing credentials):

```sh
docker cp 'Data Collection/03_Processed_Data/weekly_indices_2021_2025.csv' \
  freightiq-verification-db:/tmp/weekly_indices_2021_2025.csv
docker exec -i freightiq-verification-db psql -X -U "$FREIGHTIQ_DB_ROLE" -d freightiq \
  -v ON_ERROR_STOP=1 < "$REVIEWED_INDEX_SQL"
```

Verify per-code count/unique dates, source ID and classification by joining `market_observations` to `data_sources` for that exact derived source; verify unchanged freight and BRENT counts. An error rolls back the transaction. For post-commit reversal, stop further ingestion and restore only the approved affected scope from the recorded backup, transactionally; do not delete all market observations or blindly delete a referenced source.

Migration 004 is independent. Test its verified preconditions before approved `psql -X -v ON_ERROR_STOP=1 -f` execution; take a schema and DB backup first. Research staging has separate DDL and ingestion and must never populate operational parameter tables. Do not apply either under index approval.

A bounded run-evidence repository was separately tested in a disposable
instance; it does not bootstrap connections or supply canonical leg IDs.
Approval to deploy DDL does not authorize storing recommendations in
the verified instance.
