<a id="reports-sprint3-final-verification-report-md"></a>
# FreightIQ Sprint 3 — final execution report

## macOS functional verification on 31 December 2026

**Sprint 3 passed 199/199** with zero failures, errors or skips and three SWIG deprecation warnings. The earlier comparability failure and 27 publication fixture errors all passed in a separate 28-case run before the full suite. The missing projection configuration and ledger were resolved without changing assertions, models or optimization code.

### Fresh research evidence

The real-clock publisher ran once with the verified 4,068-row V2 release. It added 300 observations through 30 December for **4,368 total** and published **624 forecasts** across 26 origins, covering 12 scenarios at 30 and 60 days. The reader verified all batches. The 25 origins from 6–30 December retain `RETROSPECTIVE_CATCH_UP`. Only 31 December qualified for same-day replay in Asia/Kolkata.

- Run `5cedde1cb1c640dab1c2af6190cee27f` started at 2026-12-30T20:04:34.056615Z and completed at 2026-12-30T20:04:45.799665Z. Actual completion established availability.
- The 31 December manifest SHA-256 was `53439e2255a472de9bca90d10416ec9cc49ae050f740dbe84f9a3ba6c0bc8c6c`. The ledger retains the original timestamps of this run, input and model hashes, publication seals and execution log.
- All rows remain `RESEARCH_ONLY_UNAPPROVED_SIMULATION`. The previous archive is unavailable. These results cannot establish availability at the legacy 8 December planning time or reproduce the original publication identities.

### Isolated synchronization

Docker container `freightiq-integrated-research` uses `127.0.0.1:55437`, volume `freightiq-integrated-research-data`, database `freightiq_research_test` and schema `research`. Its system ID `7725190625980727329` differs from the historical ID `7715548991061680161`. Migrations 001 and 002 and the restricted roles were applied on the empty cluster. The pinned APScheduler 3.11.2 dependency was installed in the project environment.

The dry run found no conflicts. The first synchronization inserted 4,368 observations, 624 forecasts and one execution log. Both checks counted 26 archive runs and 624 distinct forecasts in `research.sprint3_forecast_projection`. The second sync inserted zero rows and health reported no missing records. The projection login has SELECT only on the view. Private configuration and generated research data remain outside Git.

To rerun from the repository root on this configured Mac, use a subshell so the projection settings remain local to the test command.

```sh
(
  set -a
  source .env.research-projection
  set +a
  .venv/bin/python -m pytest -q -ra sprint3/tests
)
```

The private file supplies `FREIGHTIQ_FORECAST_PROJECTION_URL`, `FREIGHTIQ_RESEARCH_TEST_SYSTEM_ID` and `FREIGHTIQ_CANONICAL_SYSTEM_ID`.

### Numerical validation

All 12 modes of `python -m sprint3.validation.run --mode all` completed. Comparison with the 13 December baseline showed differences only in durations, timestamps and the calibration file path. The direct Supramax result remained USD 920,525.00 and the stochastic book-60 result remained USD 227,926.03. Synthetic acceptance recorded nine passes, zero failures and one expected block. S2 still lacks Dhamra transfer inputs and a supported forecast. This scenario limitation is separate from the passing pytest suite.

Sprint 4 also passed 88/88 in isolated regression. Windows verification remains deferred. This recovery on `sprint4` at `94a27d2` changes only this report and the [Sprint 4 report](../../sprint4/docs/SPRINT4_FINAL_VERIFICATION_REPORT.md). The relocation results below describe prior runs.

### Restoring the 31 December research snapshot on another Mac

Request the owner-only bundle `research-recovery/20261231-5cedde1c` through an authorized private channel. It contains the fresh publication ledger, frozen V2 inputs, a PostgreSQL custom dump and `SHA256SUMS`. Store it outside Git with directory mode 0700 and file mode 0600. Credentials are excluded. The original historical publication archive remains unavailable.

Use a fresh checkout of this revision with Docker Desktop, Python 3.13, the [Sprint 3 dependencies](../docs/RUNBOOK.md), frozen model artifacts and a separately configured historical reader. Run from the repository root in a dedicated shell. Stop on any mismatch or existing destination. Set `B` to the received directory.

```sh
set -eu
umask 077
B="$HOME/Developer/FreightIQ-Verification/research-recovery/20261231-5cedde1c"
(cd "$B" && echo '5593ea363277f0bfb32146b69d5720f7fef489261143f47aba9a6d24153fd1c7  SHA256SUMS' | shasum -a 256 -c - && shasum -a 256 -c SHA256SUMS)
base=FreightForcasting/data/simulated_live
test ! -e "$base/2026-12-05-v2"
test ! -e "$base/ledger/rolling_research_v2"
mkdir -p "$base/ledger"
tar -xkzf "$B/2026-12-05-v2.tar.gz" -C "$base"
tar -xkzf "$B/rolling_research_v2.tar.gz" -C "$base/ledger"
.venv/bin/python -m FreightForcasting.automation.main --status
```

Expect 4,368 observations and 624 forecasts through the 31 December origin. Later calendar dates can show as pending. Keep both schedulers off and do not republish during recovery.

Use a new Docker host or verify that the container name, volume, Compose project and loopback port 55437 are unused. The tested image was `timescale/timescaledb@sha256:322ae364eca3321cf2a48f1ef31213b87843413b3cf8feeebf54e999a26bb731`. Use PostgreSQL 16. The dump contains the migrated tables and view. Skip migrations 001 and 002 for this restore. The schema filter requires an empty namespace and excludes the TimescaleDB internal catalog, which triggered a circular foreign-key warning during export.

```sh
c=freightiq-integrated-research
db=freightiq_research_test
test -z "$(docker ps -aq --filter name=^/$c$)"
test -z "$(docker volume ls -q --filter name=^$c-data$)"
if lsof -nP -iTCP:55437 -sTCP:LISTEN; then exit 1; fi
for file in .env.research-docker .env.research .env.research-projection; do test ! -e "$file"; done
.venv/bin/python - <<'PYCONFIG'
from pathlib import Path
import secrets
with open('.env.research-docker', 'x') as f:
    f.write(Path('infra/research/docker.env.example').read_text().replace('<research-admin-password>', secrets.token_hex(32)))
PYCONFIG
docker compose -f infra/research/compose.yaml up -d --no-recreate --wait research-db
docker port "$c" 5432
docker exec "$c" psql -X -U postgres -d "$db" -c "SELECT current_database(),system_identifier,to_regnamespace('research'),to_regclass('public.freight_observations') FROM pg_control_system()"
```

Require only `127.0.0.1:55437`, the intended database name, two null object lookups and a new cluster ID distinct from the local historical cluster. Obtain the latter independently with `SELECT system_identifier FROM pg_control_system()` on that historical cluster. Never reuse the source machine's IDs by assumption.

```sh
docker exec "$c" psql -X -U postgres -d "$db" -c 'CREATE SCHEMA research'
docker exec -i "$c" pg_restore -U postgres -d "$db" --schema=research --no-owner --no-acl --single-transaction --exit-on-error < "$B/freightiq_research_test.dump"
docker exec -i "$c" psql -X -U postgres -d "$db" -v ON_ERROR_STOP=1 < infra/research/roles.sql
docker exec -it "$c" psql -X -U postgres -d "$db"
```

In psql run `\password` separately for `fiq_ledger`, `fiq_archive`, `fiq_worker`, `fiq_health` and `fiq_projection`, using different private passwords. Exit with `\q`. Copy `infra/research/runtime.env.example` to `.env.research` and `infra/research/projection.env.example` to `.env.research-projection` with mode 0600. Replace placeholders privately using the new research ID, local canonical ID and URL-encoded role passwords. Leave the historical connection unchanged.

```sh
(
  set -a
  source .env.research
  set +a
  .venv/bin/python -m FreightForcasting.simulated_live.database.sync_worker --dry-run
  .venv/bin/python -m FreightForcasting.simulated_live.database.sync_health
)
```

Require zero integrity conflicts and no missing snapshot rows, then run the projection-only pytest command above. The isolated restore rehearsal matched source row counts and full-row digests for two ingestion runs, 4,368 observations, one execution log, 26 archive runs, 624 forecasts and 624 projection rows. Extracted files matched both source directories byte for byte.

## Consolidation on the merged main baseline

The current relocation starts from merged `main` at `ccc2f15`. The
following map applies to each file under a directory: its relative path within
that directory is unchanged. The earlier execution and acceptance records
below are historical, not results from this checkout.

| Previous location | Current location | Purpose |
|---|---|---|
| `optimization/` | [optimization/](../optimization/) | Optimization, forecasting adapters, costs, oracle and recommendations |
| `config/sprint3/` | [config/](../config/) | TOML reference data and scenario settings |
| `Data Collection/02_Raw_Data/Sprint3/` | [data/raw/](../data/raw/) | Source references and local restricted snapshots |
| `Data Collection/03_Processed_Data/Sprint3/` | [data/processed/](../data/processed/) | Screened research data and provenance |
| `Data Collection/06_Validation/scripts/validate_sprint3_datasets.py` | [database/validate_sprint3_datasets.py](../database/validate_sprint3_datasets.py) | Dataset validation |
| `Data Collection/08_Code_and_Handover/scripts/export_sprint3_staging_sql.py` | [database/export_sprint3_staging_sql.py](../database/export_sprint3_staging_sql.py) | Staging SQL export |
| `Data Collection/08_Code_and_Handover/scripts/process_vessel_data.py` | [database/process_vessel_data.py](../database/process_vessel_data.py) | Vessel research processing |
| `Data Collection/08_Code_and_Handover/scripts/process_demurrage_data.py` | [database/process_demurrage_data.py](../database/process_demurrage_data.py) | Demurrage research processing |
| `contracts/sprint3/` | [contracts/](../contracts/) | Versioned JSON schemas and examples |
| `validation/sprint3/` | [validation/](../validation/) | Unified CLI and standalone demos |
| `tests/sprint3/` | [tests/](../tests/) | Regression suite and fixtures |
| `sprint3_demo/` | [demo/](../demo/) | Local Streamlit reviewer dashboard |
| `reports/sprint3/` | [reports/](./) | Requirements matrix, manifests and historical execution evidence |
| `docs/sprint3/` | [docs/](../docs/) | Runbook, API and Sprint 4 handover, and original requirements |
| `requirements-sprint3.txt` | [requirements.txt](../requirements.txt) | Sprint 3 dependency pins, in addition to the root requirements |

Canonical Python imports start with `sprint3.optimization`,
`sprint3.validation`, `sprint3.tests`, or `sprint3.demo`. The root
`optimization` package is an import-only shim: both the previous grouped API
and the historical flat imports resolve to the same canonical objects.
The frozen forecasts, models and calibration stay under Sprint 2.

The shared SQL files remain in the centralized migration directory:
[004_sprint3_optimization.sql](../../Data%20Collection/04_Database/sql/004_sprint3_optimization.sql),
[005_sprint3_validation_evidence.sql](../../Data%20Collection/04_Database/sql/005_sprint3_validation_evidence.sql),
and [research_staging_proposal.sql](../../Data%20Collection/04_Database/sql/research_staging_proposal.sql).
The existing PostgreSQL and Docker deployment remains separate from the
relocated Python utilities. No migration, database write, retraining or
container change was performed. The cross-sprint readiness evidence remains
in [verification_output/](../../verification_output/).

### Relocation regression results

- 138 project files relocated. All 199 test IDs map one-to-one, with the same
  results before and after: 171 passed, 1 failed and 27 setup errors. The failure
  and errors require stable forecast publications or an isolated research
  database that were unavailable here.
- All 12 unified modes matched after normalizing runtime and checkout-path
  metadata. All 15 standalone demos retained their exit status: 14 completed,
  and published-forecast procurement remained blocked.
- SCIP selected direct Supramax to Paradip at USD 920,525.00 and selected
  `book-60` at USD 227,926.03 expected cost. Both runs were optimal and their
  independent oracles agreed. Synthetic acceptance stayed at 9 passed and
  1 blocked (S2); formal operational acceptance was not run.
- Dependency, compilation and dataset validation checks passed. SHA-256
  checks confirmed the frozen models and calibration, datasets, TOML,
  SQL, JSON contracts, fixtures and original requirements documents
  were unchanged. Structured source comparison found only import, path and
  compatibility changes.
- The Streamlit server answered its health check on port 8503. All six
  reviewer presets ran in Streamlit AppTest. The same theme loads from both
  the repository root and the demo directory on symlink-capable checkouts.
- The read-only PostgreSQL check was refused before and after, so live
  database integrity and the database-backed Capesize verifier could not be
  confirmed. The offline frozen-model demos completed on both layouts.
  The four affected Sprint 2 scheduler policy tests also passed before and
  after using the pinned APScheduler dependency and a temporary workspace.

Use the [runbook](../docs/RUNBOOK.md) for the current setup, exact commands
and CLI options.

## Historical verification and execution records

**Decision: bounded Sprint 3 development functionality is demonstrated; formal acceptance and operational release are blocked.** The current checkout is `integration/freightiq-sprint4-ready` at `8e10bd15f5bf25d6ccf86852e12e93e2dbca54fa`, not the reference feature branch. No Sprint 4 work was performed. This report consolidates the same-HEAD execution bundle and a fresh Git/interpreter/dependency/solver identity check. The existing bundle records execution in an isolated scratch copy for commands that generate outputs. No historical reports, models, notebooks, raw data or verified database records were changed during finalization.

## Step-wise optimization package

The original package contained 19 flat implementation modules beside
`sprint3/optimization/__init__.py`. Each row below maps
`optimization/<old file>` to the linked canonical file. The canonical initializer is under `sprint3/optimization/`; each of the ten folders has a lightweight `__init__.py`.

```text
sprint3/optimization/
├── __init__.py
├── cargo_request/               schemas.py
├── reference_data/              config.py, data_loader.py
├── physical_feasibility/        constraints.py, vessel_intake.py
├── transportation_alternatives/ tide_optimizer.py, transfer_optimizer.py
├── freight_forecasting/         forecast_adapter.py, published_forecast_adapter.py
├── cost_and_uncertainty/        cost_calculator.py, scenario_generator.py
├── optimization/                solver.py, stochastic_solver.py
├── independent_verification/    oracle.py
├── final_recommendation/         explainer.py, api_contract.py
└── supporting_modules/                 baseline.py, research_datasets.py, run_repository.py
```

| Step | Old file | New file | Responsibility |
|---|---|---|---|
| 02 Cargo request | `schemas.py` | [schemas.py](../optimization/cargo_request/schemas.py) | Typed requests, units, provenance and shared validation. |
| 03 Reference data | `config.py` | [config.py](../optimization/reference_data/config.py) | TOML parsing and vessel, berth and tide configuration. |
| 03 Reference data | `data_loader.py` | [data_loader.py](../optimization/reference_data/data_loader.py) | Reference and research loaders with mode restrictions. |
| 04 Physical feasibility | `constraints.py` | [constraints.py](../optimization/physical_feasibility/constraints.py) | Vessel, port, berth and commodity feasibility checks. |
| 04 Physical feasibility | `vessel_intake.py` | [vessel_intake.py](../optimization/physical_feasibility/vessel_intake.py) | Capacity, draft and WMT/DMT calculations. |
| 05 Alternatives | `tide_optimizer.py` | [tide_optimizer.py](../optimization/transportation_alternatives/tide_optimizer.py) | Tide-window feasibility and waiting time. |
| 05 Alternatives | `transfer_optimizer.py` | [transfer_optimizer.py](../optimization/transportation_alternatives/transfer_optimizer.py) | Lighterage, transshipment, onward legs and delivery constraints. |
| 06 Forecasting | `forecast_adapter.py` | [forecast_adapter.py](../optimization/freight_forecasting/forecast_adapter.py) | Frozen 30/60-day model inference and quantiles. |
| 06 Forecasting | `published_forecast_adapter.py` | [published_forecast_adapter.py](../optimization/freight_forecasting/published_forecast_adapter.py) | Verified publication retrieval and eligibility. |
| 07 Cost and uncertainty | `cost_calculator.py` | [cost_calculator.py](../optimization/cost_and_uncertainty/cost_calculator.py) | Freight, port, handling, waiting, demurrage and transfer costs. |
| 07 Cost and uncertainty | `scenario_generator.py` | [scenario_generator.py](../optimization/cost_and_uncertainty/scenario_generator.py) | Freight/congestion outcomes and joint probabilities. |
| 08 Optimization | `solver.py` | [solver.py](../optimization/optimization/solver.py) | Deterministic SCIP optimization and candidate selection. |
| 08 Optimization | `stochastic_solver.py` | [stochastic_solver.py](../optimization/optimization/stochastic_solver.py) | Expected-cost optimization, booking and risk metrics. |
| 09 Independent verification | `oracle.py` | [oracle.py](../optimization/independent_verification/oracle.py) | Independent enumeration and solver result comparison. |
| 10 Recommendation | `explainer.py` | [explainer.py](../optimization/final_recommendation/explainer.py) | Selected plans, costs, risks and provenance explanations. |
| 10 Recommendation | `api_contract.py` | [api_contract.py](../optimization/final_recommendation/api_contract.py) | Request interfaces and versioned response serialization. |
| Supporting | `baseline.py` | [baseline.py](../optimization/supporting_modules/baseline.py) | Comparison policies and savings calculations. |
| Supporting | `research_datasets.py` | [research_datasets.py](../optimization/supporting_modules/research_datasets.py) | Research dataset processing and provenance. |
| Supporting | `run_repository.py` | [run_repository.py](../optimization/supporting_modules/run_repository.py) | Existing PostgreSQL run and validation-evidence storage. |

Logical flow: Cargo Request → Reference Data → Physical Feasibility →
Transportation Alternatives → Freight Forecasting → Cost and Uncertainty →
Optimization → Independent Verification → Final Recommendation. The folder names
organize the code; they do not force a strict execution order. Shared schemas
and other helpers can be used by multiple stages.

Repository imports now use the canonical paths. The root initializer lazily
aliases the 19 former import paths to the same canonical module objects for
external callers. Config and research paths were adjusted for one additional
directory level; they still resolve to the original assets.

```bash
.venv/bin/python -m pip check
.venv/bin/python -m compileall -q sprint3
.venv/bin/python -m pytest -v sprint3/tests
.venv/bin/python -m sprint3.validation.run --mode all
.venv/bin/python -m sprint3.validation.deterministic_demo
.venv/bin/python -m sprint3.validation.stochastic_optimization_demo
.venv/bin/python -m FreightForcasting.verify_capesize
```

Before and after restructuring: **194 collected; 174 passed, 3 failed,
17 setup errors, 0 skipped**. The same published-forecast tests fail for
missing research publication prerequisites. Dependency and compile checks
passed. Normalized AST comparisons confirmed that moved implementations
changed only in imports and the two root lookups; protected assets retained
their checksums. The read-only Capesize verifier passed (24 expanded and
480 legacy predictions), and the Compose database still reported 21,912 freight
observations and three validation evidence rows. The relocated repository
retrieved an existing evidence run in a read-only transaction. No database or
Docker changes were made for this restructuring.

All 12 unified modes produced equivalent results after normalizing execution
times, generated timestamps and the isolated checkout prefix in calibration
provenance. The deterministic demo selected direct Supramax/Paradip at
USD 920,525.00; the stochastic demo selected `book-60` at USD 227,926.03
expected cost. Both remained optimal and agreed with the independent oracle.
Synthetic acceptance stayed at nine passes and one block (S2).
The 15 legacy demo commands retained their exit statuses: 14 succeeded, and
the published-forecast demo remained blocked by the same research publication
prerequisite.

## Local Streamlit reviewer demo

This temporary reviewer console calls the existing Sprint 3 engine and stays
separate from the Sprint 4 UI and API. From the repository root on macOS:

```bash
.venv/bin/python -m pip install -r sprint3/demo/requirements-demo.txt
(cd sprint3/demo && ../../.venv/bin/python -m streamlit run app.py --server.port 8503 --server.address 127.0.0.1 --server.headless true)
```

Open [the local demo](http://127.0.0.1:8503). Launching inside the demo folder
loads its local theme. The app does not run migrations, write run results to
PostgreSQL, or manipulate Docker. It can read stored evidence using the
configured database or a separately supplied `SPRINT3_EVIDENCE_DATABASE_URL`.

**Suggested review (12 minutes):**

1. **0–2 min:** Show System availability, then Architecture & Flow. Explain
   why the nine stages are logical rather than a mandatory sequence.
2. **2–4 min:** Load A, keep the 10,000 WMT coking-coal request at 8% moisture,
   and run. Explain vessel rejection, SCIP selection, the independent
   oracle, and the dynamically costed B0/B1 comparison.
3. **4–6 min:** Explore the historical frozen 30/60-day quantiles in Freight
   Forecasts. Point out the interval, checksums, and synthetic spot input.
4. **6–8 min:** Load B and run the 7.8 m Haldia fixture. Show retained and
   transferred WMT and the cost of complete alternatives. In What-if,
   change the synthetic lighterage rate from USD 3 to USD 5/WMT and rerun.
   Use C to inspect the two synthetic transshipment legs and cargo balance.
5. **8–11 min:** Load D, run, then inspect joint probabilities and booking
   decisions. Keep the 2025-09-01 as-of date and 80-day synthetic deadline
   for the starting case. Explain that scenario weights are approximations.
6. **11–12 min:** Show E (infeasible) or F (operational reference gate),
   then distinguish formal Dhamra S2 from the synthetic transfer fixture.
   Close with Verification & Status and the remaining publication blocker.

The demo does not approve procurement. The booking scenario uses historical
frozen forecasts alongside a separately dated, synthetic physical fixture.
Only input changes supported by the reused fixtures are editable. A missing
research publication is shown as blocked, not replaced by frozen forecasts.

## Milestones

| Phase | Status | Observed evidence |
|---|---|---|
| 1 — Architecture | PASS | Read repository and integration paths; Sprint 1 data identity and Sprint 2 verifier confirmed. |
| 2 — Package/schema | PARTIAL | Python 3.13.17, pip integrity, OR-Tools 9.15.6755, SCIP 10.0.0 and LightGBM 4.7.0 pass; ten designed tables are not deployed. |
| 2.5 — Requirements | PARTIAL | Original Action Plan and mentor review traced; no complete Dhamra, operational laycan/cost data or full acceptance. |
| 3 — Physical constraints | PASS, synthetic | Capacity, draft, LOA/beam, compatibility, units and missing-input regression exercised. |
| 4 — Deterministic MILP | PASS, synthetic | SCIP selects direct Supramax/Paradip at USD 920,525; brute force agrees; infeasible case returns no plan. |
| 5 — Tide and transfer | PARTIAL | Tide intake, lighterage and two-leg transfer demonstrated; closure wait comparator is rejected, so two nominal switch prices are invalid. |
| 6 — Frozen forecasts | PASS, frozen scope | All 12 tuples and both horizons; 24 expanded/480 legacy predictions, point-in-time features and database/CSV parity; Dhamra unsupported. |
| 7 — Stochastic | PASS, synthetic | SCIP selects +60 at USD 227,926.03; oracle agrees; nine weighted scenarios and bounded booking schedule. |
| 7.5 — Correctness | PASS, bounded core | Independent arithmetic and adversarial/randomized checks; not a proof beyond the modeled candidate set. |
| 8 — Acceptance | PARTIAL | S1, S3–S10 fixture PASS, S2 BLOCKED; formal S1–S10 NOT RUN. |
| 9 — Baseline/replay/sensitivity | PARTIAL | Synthetic savings 10.6619%; replay −0.11405%; 14 solver/oracle sensitivity runs, not commercial evidence. |
| 10 — Explainability/contract | PARTIAL | Both generated response shapes validate; composed response lacks fully wired physical rejection details and approved provenance. |
| 11 — Closure | PARTIAL | Verification package complete; published-forecast integration tests, production deployment/persistence and formal signoff unresolved. |

## Environment and regression

194 tests collected: **174 passed, 3 failed, 0 skipped, 17 setup errors**, 3 warnings, pytest 13.47 s, exit 1. Failures and setup errors concern the existing published-forecast integration: configured isolated projection-target identity and sealed research ledger are missing; this is not evidence of incorrect frozen quantiles. The suite called “offline” in the runbook is therefore not fully checkout-local. Compileall, pip check and Git whitespace check passed. Only the untracked audit directory was reported by the current Git check.

## Database, data sources, and model

The existing verified PostgreSQL target at localhost:55433 was checked read-only: 21,912 freight observations, 12 combinations, 1,263 Brent observations, four ports and zero berth rows, with checked FK constraints validated. No community indices were deployed: the CSV contains 771 rows (257 each BCI/BDI/BPI). Migration 004 tables: 0/10 present. Research staging: 0/2 present. Prior disposable evidence reports successful repeatability, FK/invalid-row rejection, research staging idempotence, market-index ingestion and snapshot repository round-trip/rollback; the current checkout retains exit markers and/or narrative but not all cited raw logs. These disposable operations were **not rerun** under this verification, and do not imply deployment. The snapshot repository is not canonical vessel/berth/lane or multi-leg result persistence. See the [historical closure report](#reports-sprint3-sprint3-closure-report-md).

Model SHA-256 `8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6` matches the expected and calibration-bound model; 30/60-day quantiles are ordered for supported keys. Notebook strict serialized-booster reproduction remains unresolved. The original forecast-path comparison recorded a committed requirements.txt difference (not a verification edit); no unintended working-tree forecast/model/notebook changes observed.

Dataset validator: 68,337 vessel source rows, 11,727 retained bulk carriers, 174 quarantined; 2,500 demurrage records, 1,823 derived rates, 677 zero-hour rows, outliers reported by group. Reference loaders and tests maintain research-only provenance; neither reported vessel particulars nor design port references supply verified drafts, usable capacity, berth limits or tariffs. Lighterage references are component prices, not full quotes; Dhamra berth data are design references, not operating approvals. Licensing remains unestablished for redistribution.

## Recommendation and financial results

Composed fixture: 10,000 WMT coking coal, 8% moisture, 9,200 DMT, Hay Point → Paradip. Panamax passes 14.5 m draft (loaded 8.077 m), 300 m LOA (225 m), 40 m beam (32 m) and 65,000 WMT capacity. Capesize passes draft/LOA/cargo intake but fails beam (45 m vs 40 m). No tide slot is required; no transfer used. The synthetic physical fixture date and historical forecast origin are intentionally separate; this demonstrates component interoperability, not a schedulable historical/commercial voyage.

Panamax calibrated USD/DMT quantiles at 30 days: 20.778052 / 21.540918 / 28.103160; 60 days: 20.417963 / 21.026144 / 28.346466. Direct +60 plan OPTIMAL at USD 227,926.03; runner-up +30 at USD 230,142.72. Expected freight 211,966.03, port 5,000, handling 5,000, congestion waiting 960, onward 5,000, demurrage/lighterage/transshipment zero. Oracle agrees and serialized JSON validates. The composed driver bridges physical feasibility and stochastic costing: the flat recommendation omits the prior physical rejection trace, baseline comparisons and detailed physical binding constraints, although the separate deterministic explanation supplies those structures. No single production request interface loads approved references, generates all physical/transfer candidates, evaluates frozen forecasts/scenarios, and emits/persists the complete recommendation.

B0 and B1 each USD 1,030,400 against USD 920,540 optimized, a savings of USD 109,860 (10.6619%). Both policies use the fixture basis; B1 selects direct here and its fallback is separately tested. Replay freezes selections before outcome lookup; 2021–2023 training, first half of 2024 iteration selection, second half calibration, previously inspected synthetic 2025 evaluation. The three realized baseline costs total USD 670,761; FreightIQ realized USD 671,526 (−USD 765 / −0.11405%). The results neither establish a new holdout nor support commercial savings. The sensitivity appendix records all 14 runs.

## Documentation reconciliation and readiness

The traceability document mixes earlier phase snapshots with closure: absent Dhamra references, blocked Docker testing and stochastic explainability gaps in early sections should be read as historical. Dhamra design references, Docker/verified read-only checks and stochastic JSON now exist; those do not resolve operational limits, formal scenarios or deployment. The final requirements matrix refers to a disposable log not present in the checkout; preserve and attach raw evidence in any deployment review.

| Readiness dimension | Decision |
|---|---|
| Software implementation | Bounded development path verified; overall PARTIAL (regression is not green). |
| Mathematical optimization | PASS on bounded fixtures, except closure transfer switch-price presentation. |
| End-to-end execution | PASS composed synthetic; PARTIAL unified production workflow. |
| Synthetic acceptance | PARTIAL, 9 PASS / 0 FAIL / 1 BLOCKED. |
| Operational datasets | BLOCKED, unverified vessel/berth/charter/market and transfer inputs. |
| Database deployment | BLOCKED, approvals and deployment pending; Sprint 1 intact. |
| Formal Sprint 3 acceptance | BLOCKED, 0/10 executed and mentor approval pending. |

No stage, commit, push or merge was performed.

## S1–S10 execution: synthetic versus formal

Source: Action Plan §9 pp. 11–12 (PDF extraction), mentor review, original scenario catalog, and executed fixture output. The action plan requires physically valid plans, matching business behavior and oracle agreement. “PASS” below means only the bounded fixture assertion passed; **all ten formal cases are NOT RUN**. No S2 forecast or costs were invented.

| ID | Original objective and expected result | Actual inputs, alternatives and execution | Actual decision/outcome | Depth / status |
|---|---|---|---|---|
| S1 | Haldia neap tide 7.8 m: report shortfall, compare wait/demurrage against lighterage, show break-even, reject full-laden Panamax | 10,000 WMT synthetic coking coal; supplied lighterage USD 1,100 vs direct/wait USD 1,200; one-point costs, no physical/forecast recomputation in runner. Separate transfer demo checks tide, intake and shortfall. | SCIP selected lighterage; oracle agreed. | Supplied costs; **PASS** |
| S2 | Large Haldia-region coking coal: reject direct Capesize; evaluate priced deep-water/Dhamra transfer or cheaper smaller vessel | 120,000 WMT Capesize to synthetic Haldia; dimension rejection. No accepted Dhamra forecast or fully priced/timed comparison; no SCIP/oracle selection. | Direct rejected; no replacement strategy selected. | Physical rejection only; **BLOCKED** |
| S3 | Paradip mechanized vs manual: compatible coking-coal berth, berth-specific expected demurrage | 10,000 WMT coking coal; Panamax; mechanized permits coal, manual fixture permits iron ore only. No forecasts, prices, SCIP or oracle. | Mechanized eligible; manual rejected. No optimization decision. | Berth component; **PASS** |
| S4 | Visakhapatnam oversized vessel: hard LOA/beam rejection even if cheaper; log violated limit | 10,000 WMT synthetic coal, Panamax vs Capesize; physical checks and calculated deterministic costs; no forecasts. | SCIP selected Panamax; Capesize rejected on dimensions; oracle agreed. | Bounded deterministic; **PASS** |
| S5 | Paradip >5 days at 15%: price expected demurrage and permit a shift if another port wins | One Paradip candidate with supplied 0.85 × USD 300 and 0.15 × USD 600; severe fixture includes USD 300 demurrage. No alternative port, forecast or physical run. | USD 345 expected, including USD 45 demurrage; SCIP and oracle agreed. | Supplied scenarios; **PASS** |
| S6 | +30 Q90 spike vs falling Q50: show chance of rate falling and expected saving; choose now/wait within laycan | Actual frozen Paradip/Panamax/coking-coal Q30 and Q60 at 2025-09-01; validates horizon identity only. No injected spike, competing costs, physical check, solver or oracle. | Both horizons accepted; no strategy/probability-of-fall decision. | Forecast component; **PASS** |
| S7 | Tight laycan: book now and identify forgone delayed savings | Actual +30 forecast at 2025-09-01, laycan end Sept 20, deadline Nov 1, ship readiness +20 days. Schedule function rejects +30; no spot alternative cost or solver/oracle. | Wait rejected; no executed immediate-booking selection. | Schedule component; **PASS** |
| S8 | About 40,000 t: smaller hull beats larger where deadfreight applies | 40,000 WMT coking coal, Supramax/Panamax/Capesize at Paradip, synthetic USD/DMT 95/112/84; dimensions and deterministic costs, no frozen forecast/deadfreight pricing. | SCIP selected Supramax; oracle agreed. | Bounded deterministic; **PASS** |
| S9 | Three-day Bay of Bengal cyclone closure: recompute disruption and compare with base | One supplied plan; 0.7 × USD 300 base and 0.3 × USD 900 closure; closure includes USD 300 wait + USD 300 demurrage. No regenerated routes/physical costs or forecast. | USD 480 weighted, +USD 180 vs USD 300 base; solver/oracle agreed. | Supplied scenarios; **PASS** |
| S10 | No vessel jointly meets draft/LOA/laycan: reasoned infeasibility | 130,000 WMT at Haldia, Panamax and Capesize, deterministic physical inputs; no unified laycan or forecast. | INFEASIBLE; no plan selected; oracle agreed. | Deterministic no-plan case; **PASS** |

**Totals:** 9 PASS, 0 FAIL, 1 BLOCKED in the synthetic runner; 0/10 formal cases executed. For S10, the infeasible status is the expected result, not a test failure. For S2, passing the direct-rejection assertion is not acceptance of a transfer solution.

## Sprint 3 mathematical verification

Independent arithmetic uses the emitted fixture inputs and scenario rows, not production cost functions. Comparisons below are scoped to the supplied finite candidate sets.

| Check | Independent calculation | Comparison |
|---|---|---|
| WMT → DMT | 10,000 × (1 − 0.08) = 9,200 DMT | Matches deterministic and composed fixture. |
| Freight | 9,200 × 98 = USD 901,600 | Matches deterministic Supramax freight line. |
| Deterministic total | 901,600 + 500 + 18,400 + 15 + 10 = USD 920,525 | Matches SCIP and brute force; this fixture is distinct from the Phase 9 baseline fixture. |
| Draft/intake | 65,000 × (7.8 − 7)/(14 − 7) = 7,428.571429 WMT; 10,000 minus that = 2,571.428571 WMT shortfall | Matches Phase 5. Removing exactly the shortfall yields 7.8 m; it cannot fix excessive LOA or beam. Below light draft is infeasible; usable cargo caps the linear result at/above laden draft. |
| Lighterage | 2,571.428571 × USD 3/WMT = USD 7,714.285714; the total of USD 736,938.285714 leaves USD 729,224 including other charges | Matches the transfer output; fixed costs are additive, not multiplied by tonnes. |
| Transshipment | 10,000 WMT onward equals 10,000 WMT inbound in the two-leg fixture; 10,000 × USD 3/WMT = USD 30,000 variable transfer charge | Matches closure comparator arithmetic; total USD 1,488,299 includes other transport and handling costs. This is not S2 acceptance. |
| Demurrage | DEM-0000000002: 71,263.48 ÷ 15.22 × 24 = USD 112,373.424442/day. Illustrative counted 3.5 days less 2 allowed = 1.5 chargeable days; total USD 168,560.136662 | Matches demo. The rate is research-derived, not contractual. |
| Joint probabilities | Freight (0.3, 0.4, 0.3) crossed with assumed congestion (0.7, 0.2, 0.1) gives (0.21, 0.06, 0.03; 0.28, 0.08, 0.04; 0.21, 0.06, 0.03); sum 1.0 | Emitted sum 1.0000000000000002 due to binary rounding. This three-point approximation is not an exact calibrated distribution or an empirical probability the rate falls. |
| Expected cost | Weighted sum of the nine +60 scenario totals = USD 227,926.032011; weighted freight = USD 211,966.032011. Add 5,000 port + 5,000 handling + 960 congestion waiting + 5,000 onward; expected demurrage and transfer are zero | Matches SCIP, oracle and serialized breakdown after excluding the summary expected_total line. |
| Objective | Enumerate each feasible candidate as the sole binary selection, minimizing its cost. The composed booking costs are 494,360.00 / 230,142.72 / 227,926.03 for now/+30/+60 | +60 wins, +30 runner-up. One plan precedes scenario realization; no recourse. Infeasible positive-probability scenarios exclude a plan; no feasible plan returns INFEASIBLE. |
| Savings | 1,030,400 − 920,540 = USD 109,860; divide by 1,030,400 × 100 = 10.66187888%. Replay: −765 ÷ (229,281 + 218,346 + 223,134) × 100 = −0.11404956% | Matches emitted baseline and replay rows. Do not extrapolate either to commercial savings. |


### Validity of closure thresholds

The closure output gives a wait cost of USD 729,178 and nominal later tide at 12:00. The computed arithmetic differences give `(729178 − 729224)/2571.428571 = −0.017889 USD/WMT` for lighterage and `(729178 − 1458299)/10000 = −72.9121 USD/WMT` for transshipment. However, SCIP and its oracle reject the waiting candidate because the tide ETA does not match the explicit direct-leg arrival. These numbers are **not valid switching prices**, even though arithmetic agrees. Align the explicit leg arrival and tide evaluation, then recompute; suppress thresholds unless both alternatives are eligible. The separate synthetic booking crossover is USD 23.039786/DMT (prefer +60 on the fixture side of the threshold); none of these numbers is a commercial quote.

### Verification limits

Phase 7.5 regression tests cover invalid probabilities, cost/feasibility tampering, unsupported combinations, schedule consistency, deadlines, cargo conservation and randomized solver/oracle comparisons. Oracle agreement validates the bounded model and its input universe, not a general network optimizer, certified vessel hydrostatics, missing route alternatives, or real congestion dependence.

## Final Sprint 3 test results — 2026-12-11

| Run | Collected | Passed | Failed | Skipped | Setup errors | Warnings | Pytest duration | Exit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Full `python -m pytest -v sprint3/tests` | 194 | 174 | 3 | 0 | 17 | 3 | 13.47 s | 1 |

194 outcomes = 177 completed test bodies plus 17 setup errors. The historical 167 passes referred to the older checkout; this run includes additional published-forecast cases. The three warnings are OR-Tools SWIG type deprecations.

- `test_published_forecast_adapter.py::test_rejects_ineligible_requests[changes6-No verified publication]`: expected missing-publication diagnostic but received the earlier isolated-target configuration guard.
- `test_published_forecast_adapter.py::test_archive_to_procurement_and_oracle[Capesize-INFEASIBLE]` and `[Panamax-OPTIMAL]`: same missing isolated research URL/port/cluster identity before procurement.
- Seventeen cases in that module failed at the shared publication fixture: the canonical local rolling ledger directory is absent; the reader reports it cannot capture a stable publication. This blocks setup, not a demonstrated quantile/computation failure.
- Restore the trusted sealed 8 December research publication and supply the distinct, authorized research endpoint with its reader identity before rerunning. Do not point the adapter at the verified Sprint 1 database or create replacement forecasts. To make plain checkout CI self-contained, separate local-artifact integration tests from isolated contract/unit tests.
- The first scratch attempt also omitted the pre-existing research summary needed by sensitivity and the runner’s interpreter symlink. Both were restored in scratch before the final attempt. No tests or implementation were altered.

Compilation, final dependency check and Git whitespace check passed. The ten acceptance subprocesses are not included in the regression count.

## Remaining Sprint 3 blockers

| Item | Type | Current evidence and closure requirement |
|---|---|---|
| S2 Dhamra transshipment | External data + software integration | Direct Capesize Haldia rejection tested. Obtain current Dhamra/Haldia limits, supported route rates/forecast, onward legs and schedules, cargo inputs and authorized tariffs, then execute verified alternatives; no fabricated forecast. |
| Sandheads quote | External data | Published charge components are not an all-in cargo transfer quote. Obtain fixed and variable charges, capacity, throughput, standby/weather, handling and tax terms. |
| Dhamra onward cost and schedule | External data | Published berth dimensions are indicative; obtain approved service, connecting capacity, timed windows and all-in onward cost. |
| Light/laden draft and usable capacity | External data | Research screening provides reported particulars/DWT, not certified loading-state drafts or net usable cargo. Obtain vessel/class hydrostatics and effective load evidence. |
| Actual demurrage, laytime and laycan | External data | Claim-derived rates are not charter terms; obtain voyage-linked allowed/countable laytime, laycan, daily rates and exclusions. |
| Congestion distributions | External data + approval | Obtain port/berth-conditioned delays and approve freight/congestion dependence assumptions. |
| Operational spot rates | External data | Obtain dated and approved like-for-like commercial quotes in documented units. |
| Port/berth limits | External data | Four port records but zero berth records in verified DB. Obtain effective-dated permissible dimensions, tide datum, cargo permissions and notices. |
| Full acceptance coverage | Software + external data | S1/S5/S9 use supplied costs; S3/S6/S7 are component checks; S8 no deadfreight model; S10 no joint laycan enforcement in fixture. Build source-backed integrated acceptance and independently reconstruct feasibility/cost. |
| Published-forecast regression | Environment + test portability | Sealed rolling ledger and configured isolated projection target absent. Restore trusted artifacts and isolated target, then rerun; separate environment-dependent tests from checkout CI. |
| Unified recommendation / persistence | Software | Composed synthetic demo succeeds; no single entry point spans all physical/transfer and forecast-driven stochastic stages with authoritative inputs and fully populated explainability. Run repository stores bounded response snapshots; canonical multi-leg result/FK mapping and production retention are incomplete. |
| Community market-index ingestion | Approval | 771 CSV rows; none in verified DB. Database owner/data steward must approve provenance, target and load/rollback before deployment. |
| Migration 004 deployment | Approval | 0/10 tables in verified DB. Historical disposable pass is not deployment authorization. |
| Research staging deployment | Approval | 0/2 staging tables in verified DB. Approve isolated schema, provenance, access and rollback separately. |
| Dataset redistribution rights | Approval + external evidence | Vessel/demurrage provenance and licenses not established; community indices are not official licensed Baltic Exchange data. Keep research sources/derivatives internal. |
| Formal mentor acceptance | Approval | All ten formal scenarios NOT RUN; mentor signoff not established. |
| Final Git integration | Approval / repository state | Main and local Sprint 3 feature ref coincide in inspected refs; checkout is on the separate integration branch. Publication/merge status of integration-only work and this audit not established on main; no stage, commit, push or merge performed. |
| Legacy notebook serialization | Software/reproducibility | Frozen inference parity passes; strict original serialized-booster notebook recreation remains unresolved and was not retrained. |
| Transfer break-even presentation | Software/reporting | Arithmetic thresholds reproduced, but a rejected wait candidate cannot define a valid switching price. Report eligibility/rejections and suppress counterfactual thresholds for invalid comparators. |

## Fourteen sensitivity runs

Original and modified costs are computed on rebuilt inputs, then independently checked. Zero objective change means the winning plan did not change in that comparison; it does not mean the modified input is ignored. The transfer-sensitivity winner labeled direct is the synthetic Handymax direct candidate. The handling input is port handling USD/DMT, not a standalone port-dues perturbation.

| Parameter | Original → modified | Original → modified plan | Cost change (USD) | Modified solver | Oracle |
|---|---|---|---:|---|---|
| freight_rate | 100 → 110 USD/DMT | panamax → supramax | 36,000.00 | OPTIMAL | Agreed |
| quantity | 10000 → 55000 WMT | panamax → panamax | 4,131,000.00 | OPTIMAL | Agreed |
| moisture | 10 → 15 % | panamax → panamax | -51,000.00 | OPTIMAL | Agreed |
| handling_rate | 2 → 4 USD/DMT | panamax → panamax | 18,000.00 | OPTIMAL | Agreed |
| allowable_draft_m | 7.8 → 7.7 m | direct → direct | 0.00 | OPTIMAL | Agreed |
| lighterage_charge_usd | 3 → 6 USD/WMT | direct → direct | 0.00 | OPTIMAL | Agreed |
| transfer_throughput | 10000 → 15000 WMT/day | direct → direct | 0.00 | OPTIMAL | Agreed |
| transshipment_cost | 3 → 1 USD/WMT | direct → direct | 0.00 | OPTIMAL | Agreed |
| congestion_wait_days | 6 → 9 days | book-60 → book-60 | 540.00 | OPTIMAL | Agreed |
| congestion_probability | 0.1 → 0.25 probability | book-60 → book-60 | 1,470.00 | OPTIMAL | Agreed |
| demurrage_rate_usd_per_day | 1000 → 192295.52 USD/day | book-60 → book-60 | 172,165.97 | OPTIMAL | Agreed |
| allowed_laytime | 5 → 3 days | book-60 → book-60 | 1,300.00 | OPTIMAL | Agreed |
| delivery_deadline_days | 75 → 25 days | book-30 → book-now | 258,473.42 | OPTIMAL | Agreed |
| booking_horizon_days | 60 → 30 days | book-60 → book-30 | 2,168.50 | OPTIMAL | Agreed |

## Command exit summary

| Recorded check | Exit | Seconds |
|---|---:|---:|
| docker | 0 | 0.13 |
| git_branch | 0 | 0.03 |
| git_diff_check | 0 | 0.03 |
| git_forecast_paths | 0 | 0.03 |
| git_status_before | 0 | 0.03 |
| python | 0 | 0.01 |
| pip_check | 0 | 0.28 |
| compileall | 0 | 0.08 |
| verify_capesize | 0 | 2.28 |
| database | 0 | 1.01 |
| solver | 0 | 1.65 |
| feasibility_demo | 0 | 0.07 |
| deterministic_demo | 0 | 0.11 |
| transfer_optimization_demo | 0 | 0.11 |
| independent | 0 | 1.44 |
| datasets | 0 | 2.85 |
| run_acceptance_scenarios | 0 | 6.35 |
| forecast_optimization_demo | 0 | 1.46 |
| baseline_comparison_demo | 0 | 0.13 |
| stochastic_optimization_demo | 0 | 1.42 |
| explainable_optimization_demo | 0 | 0.43 |
| vessel_dataset_demo | 0 | 0.12 |
| demurrage_dataset_demo | 0 | 0.08 |
| port_reference_demo | 0 | 0.07 |
| market_replay | 0 | 1.49 |
| sensitivity_analysis | 0 | 1.82 |
| published_forecast_procurement_demo | 1 | 0.55 |
| closure_transfer_cases | 0 | 1.41 |
| pytest | 1 | 13.96 |
| pip_check_final | 0 | 0.2 |
| git_status_after | 0 | 0.02 |
| docker_initial | 1 | 0.22 |
| database_initial | 1 | 0.33 |
| verify_capesize_initial | 1 | 0.79 |
| pytest_initial | 1 | 14.53 |
| run_acceptance_scenarios_initial | 1 | 0.05 |
| sensitivity_analysis_initial | 1 | 1.59 |
| docker_start | 0 | 0.07 |
| e2e | 0 | 2.07 |
| plan_pdf | 127 | 0 |
| pdf_packages | 0 | 0.01 |
| git_refs | 0 | 0.01 |
| git_integrity | 0 | 0.01 |
| e2e_initial | 1 | 1.53 |
| plan_pdf_pdfkit | 0 | 0.18 |
| model_and_dataset_sha256 | 0 | 0.08 |
| original_forecast_diff | 0 | 0.01 |
| container_identity | 0 | 0.07 |
| dataset_counts | 0 | 0.02 |
| requirements_delta | 0 | 0.01 |
| git_final | 0 | 0.01 |

## Historical phase reports

These archived phase narratives preserve their original milestones and may describe older results. Use the current verification summary above for the final status.

<a id="phase2-completion-report"></a>

### Phase 2. completion report

### Summary

Phase 2 added root-level package interfaces and fail-closed TOML config
loading, empty provenance-labelled configuration templates, pinned
Sprint 3 dependencies, a provisional additive SQL migration, initial tests,
and updated architecture/setup/schema/traceability reports.

**Requirements alignment is blocked:** neither
`sprint3/docs/references/FreightIQ_Sprint3_Action_Plan.pdf` nor
`sprint3/docs/references/02_Team_Binary_FreightIQ_Review.md` was available.
No ten acceptance scenarios, mentor recommendations, official baselines,
milestones, or acceptance thresholds have been invented. See
[`REQUIREMENTS_TRACEABILITY.md`](#docs-sprint3-requirements-traceability-md).

No maritime optimization solver, production data loader, stochastic model,
or scenario generator was implemented. The migration remains unapproved and
was not applied to the verified database. Nothing was committed or pushed.

### Acceptance status

| Criterion | Status | Evidence / qualification |
|---|---|---|
| Official Action Plan and EPAM review read and reconciled | **BLOCKED** | Both requested reference documents are absent from `sprint3/docs/references/`. |
| Sprint 3 objectives/deliverables tied to cited official sections | **BLOCKED** | No authoritative source sections/pages available. Traceability file records all affected areas. |
| Ten official acceptance scenarios extracted | **BLOCKED** | Action Plan missing; acceptance template is empty by design. |
| Official mathematical formulation, vessel/port/tide/lighterage, stochastic, baseline and milestone requirements mapped | **BLOCKED** | Cannot attribute requirements to unavailable source documents. Phase 1 architecture is explicitly non-authoritative. |
| Dependency requirements inspected and conflicts checked | **PASS** | OR-Tools 9.15.6755 dependency bounds checked; binary-only resolution confirmed CPython 3.13 macOS ARM64 wheel. Existing pinned NumPy/Pandas satisfy bounds. |
| Sprint 3 dependency install and environment health | **PASS** | OR-Tools 9.15.6755 and pytest 9.2.0 installed in `.venv`; no existing `requirements.txt` pins changed; `pip check`: no broken requirements. |
| SCIP backend available | **PASS** | `CreateSolver("SCIP")` succeeded; runtime reported SCIP 10.0.0 with SoPlex 8.0.0. License review remains open for production. |
| Small integer-program correctness | **PASS** | Known optimum `(x=2, y=1)`, objective `10`, verified by SCIP. |
| Initial Sprint 3 pytest tests | **PASS** | `11 passed, 3 warnings` on final run. Warnings are SWIG deprecations from OR-Tools bindings. |
| Existing Sprint 2 forecast verifier | **PASS** | Initially blocked because the named container was stopped; after starting the existing container without changing its volume, the verifier passed all checks and read-only comparisons. |
| Additive migration compatibility | **PASS** | Existing base migration plus final `004` applied twice on a separate temporary TimescaleDB; nine tables and 111 PostgreSQL table constraints present; no rows seeded. |
| Migration applied to verified database | **NOT RUN** | Intentionally not applied; approval is not available. |
| Configuration templates contain only evidenced operational data | **PASS** | All seven TOML templates are `template_only` and empty; statuses distinguish verified/research/calibrated/assumed records. |
| Full maritime MILP, stochastic solver, independent oracle and Sprint 4 API | **NOT RUN** | Out of Phase 2 scope; only interfaces and a SCIP capability check exist. |
| Ten scenario acceptance tests | **BLOCKED** | Must be transcribed from the missing approved Action Plan before implementation or test claims. |
| Operational cost/feasibility claims | **BLOCKED** | Verified vessel, port/tide, tariffs, transfer data, moisture basis and expected-value policy are still missing. |

### Test evidence

Executed:

```text
pip check
No broken requirements found.

SCIP 10.0.0 [LP solver: SoPlex 8.0.0]
optimal objective=10 at x=2,y=1

pytest sprint3/tests
11 passed, 3 warnings

FreightForcasting.verify_capesize
Validated 8 foreign key constraints and one successful Capesize import.
Verified 24 expanded historical predictions and 480 legacy predictions.
CSV and DB values, supervised targets, chronological splits and point-in-time features match.

Disposable database migration
001 base schema applied; 004 applied twice successfully.
Nine proposed tables present; 111 PostgreSQL table constraints; no seed rows.
```

The database verifier used the existing stopped container after a non-destructive
start; the migration test used a separate disposable container on port 55434
with a temporary in-memory data mount. No verified DB schema/data was changed.

### Created/updated file structure

```text
sprint3/requirements.txt
sprint3/optimization/
  __init__.py
  api_contract.py
  config.py
  constraints.py
  cost_calculator.py
  data_loader.py
  explainer.py
  forecast_adapter.py
  oracle.py
  scenario_generator.py
  schemas.py
  solver.py
  stochastic_solver.py
  tide_optimizer.py
  vessel_intake.py
sprint3/config/
  acceptance_scenarios.toml
  congestion_scenarios.toml
  operational_costs.toml
  port_berth_constraints.toml
  stochastic_scenario_weights.toml
  tide_windows.toml
  vessel_specs.toml
sprint3/tests/
  test_config.py
  test_forecast_regression.py
  test_imports.py
  test_migration_sql.py
  test_missing_data.py
  test_solver.py
sprint3/validation/README.md
Data Collection/04_Database/sql/004_sprint3_optimization.sql
sprint3/docs/
  REQUIREMENTS_TRACEABILITY.md
  DATABASE_SCHEMA.md
  ENVIRONMENT_SETUP.md
  [updated] TECHNICAL_ARCHITECTURE.md
  [updated] IMPLEMENTATION_CHECKLIST.md
  [updated] DATA_GAP_ANALYSIS.md
sprint3/reports/PHASE2_COMPLETION_REPORT.md
```

### Phase 3 blockers

1. Supply the approved Action Plan and EPAM review; populate traceability with
   exact source sections/pages and transcribe the ten approved scenarios.
2. Reconcile the package and migration to official stochastic, baseline,
   acceptance and milestone requirements.
3. Obtain verified vessel particulars, current berth/tidal rules, costs,
   lighterage/transshipment data, moisture basis and approved expected-cost
   semantics.
4. Review the provisional migration, retention/rollback policy and SCIP
   licensing before production use.

Phase 2 stops here for review; no full solver work is included.

<a id="phase2-5-completion-report"></a>

### Phase 2.5_ completion report

### Outcome

Requirements alignment, source-qualified reference preparation and final
provisional schema validation are complete. No maritime optimization engine
was implemented. The Action Plan is draft v1.0; approval remains a Gate 0
blocker. See [REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md)
for source and page references and the exact S1-S10 business behaviors.

### Acceptance status

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Official Action Plan and EPAM review readable and requirements transcribed | PASS | Both were read; requirements and source sections/pages recorded in the traceability document. |
| Ten acceptance scenarios represented without invented numerical results | PASS | S1-S10 in `sprint3/config/acceptance_scenarios.toml`; execution status remains `not_run`. |
| Vessel, port, tide, transfer, cost and congestion values source-tagged | PASS | Configuration and [REFERENCE_DATA_CATALOG.md](#docs-sprint3-reference-data-catalog-md) retain source, unit and verification state; unsourced operational values remain missing. |
| Quantile point weights and stochastic policy aligned | PASS | 0.3/0.4/0.3 sums to 1.0. They are a discrete approximation, not an empirical mean; freight/congestion independence is not assumed. |
| Revised additive schema validated on a separate disposable database | PASS | Complete applicable migration sequence was run; revised migration 004 succeeded twice. Ten Sprint 3 tables, 207 constraints across the public schema, and no seed rows were verified. |
| Verified Sprint 1/2 database unaffected | PASS | Read-only check: 21,912 freight observations, 12 scenarios, zero Sprint 3 tables on the verified DB. No migration was run against it. |
| `pip check` | PASS | `No broken requirements found.` |
| `pytest -v sprint3/tests` | PASS | 13 passed; 3 upstream SWIG deprecation warnings. |
| `python -m FreightForcasting.verify_capesize` | PASS | Eight foreign-key checks and Capesize import passed; 24 expanded and 480 legacy predictions matched; CSV/database and target/split/feature checks passed. |
| Full `validate_db.py --read-only` helper | BLOCKED | The project environment lacks `psycopg`; it was not installed. The required read-only DB state was checked directly, and the forecast verifier completed its own DB validations. |
| Operational feasibility or numerical S1-S10 outcomes | NOT RUN | Solver is intentionally out of scope; required vessel, port, tide, transfer, cost and fixture inputs are incomplete. |
| Draft Action Plan approval and migration naming reconciliation | BLOCKED | Action Plan labels itself draft v1.0; it calls its migration 005 while local next sequence number is 004. |

### Migration validation detail

The test database used a separate disposable TimescaleDB and tmpfs data
directory. The applicable Sprint 1 schema, route import, berth seed and
distance-proxy extension ran before migration 004. The migration was applied
twice, confirming additive idempotent table/index creation. The temporary
database was stopped after checks. No verified database volume was deleted,
recreated or migrated.

### Remaining blockers and readiness

Operational data is still missing or incomplete: candidate vessel particulars
and hydrostatics; current allowable port/berth limits and Dhamra references;
dated tide windows; Sandheads/Dhamra transfer capacities and tariffs;
effective port, handling and demurrage charges; complete congestion
distributions and an approved freight/congestion dependence policy; and
numeric scenario fixtures including weight/moisture basis and laycan.
Research-stage berth rows and draft-plan ranges do not establish feasibility.

**Phase 3 readiness: CONDITIONAL / NO-GO for operational constraint modelling
or recommendations.** Proceed with non-operational interface/design work only
after Gate 0 approval. Do not treat an omitted physical limit as unrestricted,
or use synthetic/research-stage values as production defaults. Phase 2.5 is
otherwise complete and stops before solver development.

<a id="phase3-completion-report"></a>

### Phase 3. completion report

### Summary

Phase 3 adds typed maritime input models, source-aware configuration loading,
vessel intake calculations and preliminary direct-call physical feasibility
evaluation. No cost minimization MILP, transfer selection, stochastic logic or
Sprint 4 functionality was added. No acceptance scenario S1-S10 was run or
marked passed.

All reference values in `sprint3/tests/fixtures/` are explicitly synthetic
test-only values. They demonstrate rule handling, not actual vessel/port
conditions. No Capesize-Haldia forecast was created or inferred.

### Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Verify interpreter and original psycopg dependency | PASS | Project interpreter is Python 3.13.17. `requirements.txt` pins `psycopg[binary]==3.3.6`; the active `.venv` has psycopg and psycopg-binary 3.3.6. `pip check` passes; no dependency was installed or changed. |
| Resolve validator import discrepancy | BLOCKED | Plain direct launch with `.venv/bin/python` reports `No module named 'psycopg'`, while the same interpreter imports the installed package. The direct script succeeds with Python verbose-import mode and through `runpy`; no dependency restoration was needed. The mode-sensitive import discrepancy remains unresolved. |
| Run complete read-only database validator | PASS | Executed the validator with `--read-only --expect-capesize` through the project interpreter using verbose-import mode (and separately through `runpy`); it exited successfully and did not persist validation results. See subcheck results below. |
| Review official requirements and Phase 2.5 evidence | PASS | Action Plan PDF, EPAM review, traceability, formulation, reference catalog, data-gap analysis and prior completion report were reviewed. |
| Add validated typed domain models | PASS | Cargo, vessel, port, berth, tide, handling mode, transfer, cost, congestion, optimization input and feasibility results are defined in `sprint3/optimization/cargo_request/schemas.py`; units, ranges, provenance and explicit missing-data checks are tested. |
| Implement vessel capacity, draft and WMT/DMT calculations | PASS | `sprint3/optimization/physical_feasibility/vessel_intake.py` handles remaining capacity, the documented linear approximation, draft shortfall, below-light infeasibility and moisture-based unit conversion. |
| Implement physical vessel/port feasibility checks | PASS | Candidate checks cover capacity, draft, LOA, beam, applicable DWT, commodity/berth compatibility, source eligibility, dates and required tide windows; results include actual/allowed values, units, margins, provenance and rejection reasons. |
| Add read-only configuration access and validation modes | PASS | Typed TOML loaders preserve provenance and blanks. Development mode accepts explicitly synthetic fixtures; operational mode rejects unverified, incomplete or expired records. No database writes are performed. |
| Create synthetic fixtures for requested vessels and ports | PASS | Four vessel classes, four requested ports and a test-only Haldia tide window are in `sprint3/tests/fixtures/`. Fixtures include relevant capacity, LOA, beam, draft, commodity, tide and missing-data cases. |
| Add and run comprehensive Sprint 3 tests | PASS | `pytest -v sprint3/tests`: **33 passed**, with 3 OR-Tools SWIG deprecation warnings. |
| Run Phase 3 demonstration | PASS | `python -m sprint3.validation.feasibility_demo --as-of 2026-12-05` displayed synthetic cargo, eligible direct candidates, rejected candidates/reasons and permissible intake. |
| Update architecture, checklist and model documentation | PASS | Vessel, port feasibility and unit conversion docs created; architecture/checklist updated. |
| Preserve Sprint 1/2 and defer solver/acceptance work | PASS | Forecast verifier passes; no Sprint 1/2 notebooks or frozen models were changed. No migration was applied to the verified database. Cost optimization, stochastic optimization and S1-S10 remain unimplemented/unrun. |

### Environment and database validation

The original dependency manifest already includes
`psycopg[binary]==3.3.6`. The active project environment reports psycopg 3.3.6
and psycopg-binary 3.3.6, and `python -m pip check` returned
`No broken requirements found.` No package restore or upgrade was needed.

The validator's plain direct script invocation failed at its `import psycopg`.
Importing psycopg from the same `.venv` succeeds; executing the same validator
with Python verbose-import mode or through `runpy`, using arguments
`--read-only --expect-capesize`, completed all checks. The mode-sensitive
launch discrepancy is explicitly unresolved rather than hidden.
The read-only validation reported:

| Check | Result |
|---|---:|
| Freight observations | 21,912 — PASS |
| Distinct freight scenarios | 12 — PASS |
| Duplicate date/record IDs | 0 — PASS |
| Freight foreign-key orphans | 0 — PASS |
| Nonpositive rates | 0 — PASS |
| Missing port names | 0 — PASS |
| Required destination ports | 3 — PASS |
| Candidate lanes | 12 — PASS |
| Community-derived BDI/BCI/BPI rows | 0 — WARNING |
| Nonpositive community-derived indices | 0 — PASS |
| Approved observed index rows | 0 — BLOCKED |

The warning/block reflect absent community-derived/approved observed market
index records; they do not invalidate the freight-row checks or the Sprint 2
forecast verifier. The verified database remained read-only; migration 004
was not applied.

The frozen Sprint 2 verifier passed: eight foreign-key checks and Capesize
import passed; 24 expanded and 480 legacy predictions were verified; CSV/DB,
supervised-target, chronological-split and point-in-time-feature checks
matched.

### Implementation boundaries and limitations

- Draft/intake uses the Action Plan's linear approximation. It is not a
  hydrostatic or certified navigational calculation.
- The physical cargo mass used for vessel capacity is WMT. Forecasts remain
  `USD/DMT`; conversion requires explicit measured moisture. No moisture
  source or operational conversion evidence is available.
- Research-stage port and vessel records are retained but are not accepted as
  feasible inputs. Existing design/present/reference drafts are not treated as
  current allowable drafts.
- The current evaluator screens direct calls. A draft shortfall indicates
  transfer work would be needed; it does not assert lighterage capacity,
  availability, cost or feasibility.
- Tide matching is date-based at this stage. ETA, arrival-time window
  selection, laycan and waiting economics are not implemented.
- S1-S10 numerical fixtures and solver/oracle comparisons remain NOT RUN.

### Phase 4 readiness

**CONDITIONAL GO for deterministic MILP development on explicitly synthetic,
bounded test inputs only. NO-GO for operational recommendations or claims.**
The solver must consume these fail-closed interfaces and preserve provenance.
Operational runs remain blocked on approved Action Plan status and verified,
effective-dated vessel, berth, allowable-draft, tide, transfer, cost and cargo
data. Phase 3 ends here; the optimization solver is not implemented.

<a id="phase4-completion-report"></a>

### Phase 4. completion report

### Summary

Phase 4 implements a bounded deterministic direct-shipping selector for one
cargo request, transparent direct cost breakdowns, and an independent
brute-force oracle. The selector revalidates physical candidates, requires
complete explicit costs, creates one SCIP binary per eligible candidate, and
enforces exactly one selection.

The implementation and demonstration use only isolated synthetic fixtures and
synthetic cost schedules. This is development evidence, not operational
readiness, a booking recommendation, a savings claim, or approval of the draft
Action Plan. The complete stochastic model and official S1-S10 acceptance
scenarios remain out of scope or unrun.

### Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Explicit, validated direct candidate and result contracts | PASS | `sprint3/optimization/cargo_request/schemas.py` includes cost input/breakdown, candidate plan, deterministic request, decision, status and diagnostics contracts. Finite values, units, currencies, moisture conversion and exactly-one result consistency are validated. |
| Deterministic direct cost decomposition | PASS | `sprint3/optimization/cost_and_uncertainty/cost_calculator.py` calculates freight, fixed port charge, handling, waiting, demurrage and supported optional direct charges with line-level provenance and units. |
| WMT/DMT conversions and freight unit | PASS | Freight is constrained to `USD/DMT`; WMT-to-DMT requires explicit moisture. Tests verify a hand-calculated 10,000 WMT at 10% moisture becomes 9,000 DMT. DMT-only cost can be calculated without inferring WMT. |
| Missing data versus explicit zero | PASS | Missing required rates/charges or billable quantities block a candidate; an explicitly supplied zero charge or zero days is accepted. |
| Avoid double-counting included costs | PASS | Bunker and vessel-hire inclusion must be explicit; included lines remain traceable but add zero. Other direct charges require an explicit inclusion flag. |
| SCIP direct MILP, one binary per eligible candidate | PASS | `sprint3/optimization/optimization/solver.py` creates one binary per candidate with revalidated physical feasibility and complete costs, then applies `sum(x_i) = 1`. Model counts are returned. |
| Status mapping, tie handling and diagnostics | PASS | Result status distinguishes optimal, feasible, infeasible, insufficient data, unsupported, invalid input, not solved and solver unavailable. Equal optima use a documented lexicographic candidate-ID tie rule without changing the objective. Rejection reasons and bounds are surfaced. |
| Revalidate physical constraints before solving | PASS | Solver reevaluates vessel, port, berth, tide, provenance and effective-date constraints rather than trusting a supplied feasibility flag. Operational mode rejects synthetic records. |
| Independent exhaustive oracle | PASS | `sprint3/optimization/independent_verification/oracle.py` independently recomputes physical limits and direct cost without calling the Phase 3 constraint evaluator or cost calculator. Solver/oracle compare feasible IDs, objective and selected optimum. |
| Synthetic tests for requested direct behaviors | PASS | New targeted Phase 4 tests cover conversion, missing/zero charges, inclusion, candidate selection, ties, rejection, unsupported/missing data, solver failure, forged-feasibility rejection, oracle comparison, fixed-seed cases and all four vessel classes. No official acceptance result is inferred. |
| Synthetic JSON CLI demonstration | PASS | `.venv/bin/python -m sprint3.validation.deterministic_demo` returned `OPTIMAL`, two eligible candidates, a beam-limit rejection, and an independently matching objective. |
| Sprint 3 regression suite | PASS | `.venv/bin/python -m pytest -v sprint3/tests`: **58 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Dependency consistency | PASS | `.venv/bin/python -m pip check`: `No broken requirements found.` No dependencies or manifest files were changed in Phase 4. |
| Sprint 2 forecast regression | PASS | `.venv/bin/python -m FreightForcasting.verify_capesize` passed: 8 foreign-key checks, Capesize import, 24 expanded and 480 legacy predictions; CSV/DB, target, chronological split and point-in-time checks matched. Frozen forecast behavior remains intact. This does not resolve the previously documented strict serialized-booster equality acceptance issue. |
| Migration 004 and verified database | PASS | No migration or database write was executed during Phase 4. The Sprint 2 forecast verifier ran as the requested read-only regression. Migration 004 was not applied to the verified database. |
| Frozen models and Sprint 1/2 notebooks | PASS | No model, notebook, ingestion, migration or original dependency files were edited in Phase 4. |
| Stochastic/booking/transfer/baseline model | NOT RUN | Deliberately excluded: no Q10/Q50/Q90 objective, joint congestion probabilities, booking-time choice, ETA/laycan, tide-slot optimization, lighterage/transshipment or B0/B1 comparison was added. |
| Official acceptance S1 | NOT RUN | Required scenario quantity, source-backed hydrostatics, tide schedule, transfer/cost terms and laycan remain incomplete. |
| Official acceptance S2 | NOT RUN | Required scenario quantity, route, Dhamra berth/service/cost data and supported forecast mapping remain incomplete. No Capesize-Haldia forecast was created. |
| Official acceptance S3 | NOT RUN | Source-backed berth permissions, cargo/vessel details, laytime and demurrage tariff remain incomplete. |
| Official acceptance S4 | NOT RUN | The synthetic beam-limit behavior is covered, but the official selected vessel and source-backed berth LOA/beam limits are missing. |
| Official acceptance S5 | NOT RUN | A single congestion stress condition is not a full distribution; dependency policy and demurrage/alternative costs remain incomplete. |
| Official acceptance S6 | NOT RUN | Route, current rate, laycan and joint forecast scenario inputs remain incomplete. |
| Official acceptance S7 | NOT RUN | Actual laycan, route/ETA and current rate are missing; booking-now tradeoff is not implemented. |
| Official acceptance S8 | NOT RUN | Exact commodity, route, weight/moisture basis, vessel capacities and cost schedules remain incomplete. |
| Official acceptance S9 | NOT RUN | Exact closure port, probability, candidate set and tariffs remain incomplete. |
| Official acceptance S10 | NOT RUN | Official numeric fixture is absent. Synthetic infeasibility behavior is tested but is not S10 acceptance. |
| Operational maritime optimization readiness | BLOCKED | No complete verified/effective-dated vessel, berth, allowable-draft, tide, cost or cargo-moisture dataset exists; draft Action Plan approval and official acceptance inputs are unresolved. |

### Demonstration evidence

The JSON demonstration used a synthetic cargo request of 10,000 WMT coking
coal at 8% moisture, corresponding to 9,200 DMT. It evaluated synthetic
Supramax, Panamax and Capesize options at a synthetic Paradip berth:

- SCIP version: `SCIP 10.0.0 [LP solver: SoPlex 8.0.0]`.
- Model: 2 eligible-candidate binary variables and 1 exactly-one constraint.
- Result: `OPTIMAL`; synthetic objective **USD 920,525**.
- Selected: synthetic Supramax candidate.
- Rejected: synthetic Capesize candidate, because the fixture's beam exceeds
  the synthetic berth limit.
- Independent oracle: matching feasible candidate set and objective; verified.
- The output explicitly reports `operational_recommendation: false` and an
  empty list of official acceptance scenarios executed.

These values are test inputs/results only and are not market prices or
operational dimensions.

During implementation, one focused cost test initially used an incorrect
hand-calculated expected subtotal. The line items were recomputed
independently (`900,000 + 500 + 18,000 + 20 + 20 = USD 918,540`), the
expectation was corrected, and the focused and complete test suites then
passed.

### Files added or updated

Implementation:

- `sprint3/optimization/cost_and_uncertainty/cost_calculator.py`
- `sprint3/optimization/independent_verification/oracle.py`
- `sprint3/optimization/cargo_request/schemas.py`
- `sprint3/optimization/optimization/solver.py`
- `sprint3/tests/deterministic_fixtures.py`
- `sprint3/tests/test_deterministic_costs.py`
- `sprint3/tests/test_deterministic_solver.py`
- `sprint3/validation/deterministic_demo.py`

Documentation:

- `sprint3/docs/DETERMINISTIC_MILP.md`
- `sprint3/docs/DIRECT_COST_MODEL.md`
- `sprint3/docs/INDEPENDENT_ORACLE.md`
- Updated `sprint3/docs/MATHEMATICAL_FORMULATION.md`
- Updated `sprint3/docs/TECHNICAL_ARCHITECTURE.md`
- Updated `sprint3/docs/IMPLEMENTATION_CHECKLIST.md`
- Updated `sprint3/docs/DATA_GAP_ANALYSIS.md`

### Remaining limitations and handoff

This model selects a single indivisible direct option. It does not allocate
multiple cargo parcels across vessels, derive waiting/demurrage from laytime,
calculate ETA or sailing distance, choose tide slots, optimize transfer modes,
consume forecasts, or estimate stochastic expected cost. Current synthetic
inputs must remain isolated from operational configuration.

Phase 4 is complete for deterministic development modeling. Further
operational work remains blocked until the Action Plan is approved and
source-backed vessel/port/tide/cargo/cost data are supplied. S1-S10 remain
unexecuted and unpassed.

<a id="phase5-completion-report"></a>

### Phase 5. completion report

### Summary

Phase 5 adds deterministic tide-window timing and cost evaluation,
single-operation lighterage and two-leg transshipment alternatives, complete
plan selection with SCIP, and an independent exhaustive verifier. It builds
on the Phase 4 direct selector and preserves that interface.

All Phase 5 examples and fixtures are synthetic development evidence. No
operational maritime data was fabricated, no forecasts or stochastic
optimization were integrated, no migration was applied, and Sprint 4 work
was not performed. The draft Action Plan remains unapproved and official
acceptance scenarios S1-S10 remain unexecuted.

### Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Explicit tide-slot timing | PASS | Arrival window, entry, transit fit, handling, waiting and delivery deadline are checked by `sprint3/optimization/transportation_alternatives/tide_optimizer.py`. |
| Tide draft semantics and physical feasibility | PASS | Tide height cannot substitute for allowable draft; datum, UKC semantics, source status and physical feasibility are required. |
| Waiting and demurrage cost | PASS | Separate day-based lines require explicit rates, laytime, counted time and waiting-count policy; missing terms block cost. |
| Lighterage alternative | PASS | One complete mother-vessel plus onward lighter leg is checked for draft-limited intake, service data, capacity, commodity, transfer duration, loss, tide requirements and cost. |
| Transshipment alternative | PASS | Exactly two connected legs, explicit hub/service, capacity, duration, loss, storage and cost are required; onward departure timing is checked. |
| Direct and transfer plan selection | PASS | SCIP selects one complete eligible supplied plan via binary variables and an exactly-one constraint; stable tie handling and diagnostics are preserved. |
| Independent exhaustive verification | PASS | Oracle independently recalculates physical feasibility, schedule, transfer, cargo conservation and costs for the bounded candidate list; verifies selected optimum. |
| Tide ETA tied to leg | PASS | Transfer-plan validation and oracle require the tide decision's estimated arrival timestamp to equal the explicit leg arrival timestamp. |
| Focused Phase 5 suite | PASS | `.venv/bin/python -m pytest -q sprint3/tests/test_tide_optimizer.py sprint3/tests/test_transfer_optimizer.py sprint3/tests/test_phase5_solver_oracle.py`: **38 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Full Sprint 3 suite | PASS | `.venv/bin/python -m pytest -v sprint3/tests`: **96 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Python compilation | PASS | `py_compile` succeeded for optimization modules, Phase 5 demo and focused test/fixture modules. |
| Synthetic transfer demonstration | PASS | JSON CLI returned `OPTIMAL`, selected `synthetic-direct-handymax`, and reported independent oracle verification `true`; three candidates had the synthetic Haldia destination. |
| Phase 4 deterministic direct regression | PASS | `.venv/bin/python -m sprint3.validation.deterministic_demo` emitted a synthetic SCIP plan and oracle-verification result. |
| Dependency consistency | PASS | `.venv/bin/python -m pip check`: `No broken requirements found.` |
| Sprint 2 forecast regression | PASS | `.venv/bin/python -m FreightForcasting.verify_capesize`: validated 8 foreign keys, imported Capesize, verified 24 expanded and 480 legacy predictions, and matched CSV/DB values, targets, chronological splits and point-in-time features. |
| Verified database unchanged by Phase 5 | PASS | No database write or migration command was executed. The forecast verifier was the existing regression command; Phase 5 code does not invoke migration 004. |
| Frozen Sprint 2 models/notebooks unchanged | PASS | No forecast model, notebook, ingestion code or original dependency manifest was edited for Phase 5. |
| Forecast integration and stochastic optimization | NOT RUN | Deliberately outside this phase; no forecast adapter, quantile/congestion objective, joint scenario probability, or statistical expected cost was added. |
| Booking timing, ETA derivation and laycan optimization | NOT RUN | The model uses explicit timestamps; it does not derive voyage ETA from route distance or optimize booking offsets/laycan. |
| Baseline comparison and savings | NOT RUN | B0/B1 are not implemented; no savings claim is made. |
| Official acceptance scenarios S1-S10 | NOT RUN | Draft Action Plan scenario inputs remain incomplete; synthetic tests do not count as official acceptance. |
| Operational readiness | BLOCKED | Verified current tide slots, vessel/berth particulars, transfer services, effective tariffs and approved requirements are not available. |

### Known limitations and risks

- The linear draft/intake relation remains a simplified approximation, not
  certified hydrostatics.
- A tide slot and its time durations are treated as supplied evidence; no
  tide prediction, navigation, current, weather or pilotage model exists.
- Lighterage supports a single explicit lighter operation; capacity shortage
  is unsupported rather than implicitly batched into multiple trips.
- Transshipment supports exactly two legs and one service; it is not a route
  or fleet optimizer.
- Complete-plan selection optimizes only the finite alternatives provided to
  it; it does not build the full action-plan MILP.
- Every fixture value, including the 7.8 m Haldia demonstration value, is
  synthetic test-only. It is not an observed tide or general port limit.
- The Action Plan is a draft; commercial and marine inputs require approval
  and effective-dated source verification.

### Readiness decision

**Phase 5 is complete for synthetic deterministic development. Readiness for
Phase 6 is conditional on review of the implementation, definition of the
next scope, and continued separation of synthetic and operational evidence.
Operational use remains blocked.** No S1-S10 pass, market saving, or real
maritime feasibility is asserted.

<a id="phase6-completion-report"></a>

### Phase 6. completion report

### Summary

Phase 6 connects the existing frozen Capesize-inclusive Sprint 2 forecast
engine to the deterministic Sprint 3 optimization interfaces. It does not
retrain, replace or modify the frozen model. It loads the Capesize-inclusive
bundle explicitly, derives the support matrix from observations, rejects
unsupported exact tuples and horizons, preserves Q10/Q50/Q90 provenance, and
uses calibrated Q10/Q90 bounds with Q50 as the Q50-based objective rate.

No migration 004 write was performed. No stochastic scenario weighting,
congestion probability, CVaR, booking-time choice or Sprint 4 implementation
was added. S1-S10 remain unexecuted.

### Acceptance criteria

Final executed total: **112 Sprint 3 tests passed**.

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Frozen bundle loads through Capesize-inclusive path | PASS | `FrozenForecastAdapter` loads `quantile_models_capesize.joblib` once per adapter instance. |
| Model/checksum and calibration metadata preserved | PASS | Model SHA-256 `8983db...cee7c6`; calibration SHA-256 `8cb7db...e1538`; calibration/provenance are returned in distributions. |
| Exact 12-scenario support matrix | PASS | 12 exact tuples derived from observations and tested against the documented matrix. |
| 30/60 horizons | PASS | Both horizons return ordered predictions for all 12 tuples at 2025-09-01. |
| Quantile ordering and positivity | PASS | Calibrated Q10 <= Q50 <= calibrated Q90 and positive values enforced. |
| Unsupported tuple/horizon rejection | PASS | Unknown route, category, commodity, horizon and Dhamra/Capesize-Haldia requests reject explicitly. |
| Point-in-time cutoff | PASS | Adapter uses `predict_history` with observations only at/before origin and rejects stale/future-as-of requests. |
| WMT/DMT conversion | PASS | WMT-to-DMT requires moisture and uses `WMT*(1-moisture/100)`; missing moisture rejects. |
| Correct Q50 freight arithmetic | PASS | USD/DMT forecast rate is multiplied by DMT cargo quantity in cost integration tests. |
| Independent forecast cost verification | PASS | `verify_forecast_cost_arithmetic` independently recomputes DMT and three total-cost scenarios. |
| Forecast-informed MILP/oracle agreement | PASS | Synthetic Panamax direct forecast candidate solves and matches the direct oracle. |
| Direct and transfer regressions | PASS | Both existing demonstration CLIs returned `OPTIMAL` and independently verified their synthetic results. |
| Existing forecast verifier | PASS | 8 foreign keys, 24 expanded and 480 legacy predictions passed; CSV/DB, targets and point-in-time features matched. |
| Database/CSV equivalence | PASS | The existing verified forecast verifier confirmed database/research CSV parity and frozen predictions. |
| Stochastic optimization | NOT RUN | Quantile weights, congestion probabilities and joint distribution intentionally excluded. |
| Operational readiness | BLOCKED | Historical synthetic forecasts, synthetic vessel/port/cost data and draft requirements are not operational evidence. |
| S1-S10 acceptance | NOT RUN | Official numeric acceptance cases remain unexecuted. |

<a id="phase7-completion-report"></a>

### Phase 7. completion report

### Status

- Phase 7 implementation: PASS for bounded complete-plan stochastic evidence
- Official S1-S10 acceptance: NOT RUN
- Operational readiness: BLOCKED

### Implemented

- Typed freight, congestion, joint, booking, cost, risk and stochastic result records
- Q10/Q50/Q90 three-point generation at 0.30/0.40/0.30
- Independent and supplied-joint probability generation
- Scenario-specific demurrage calculation
- SCIP one-binary-per-complete-candidate selector
- Independent stochastic enumeration oracle
- Synthetic end-to-end demonstration

### Verification

Executed verification:

- PASS: `.venv/bin/python -m pip check`
- PASS: `.venv/bin/python -m pytest -v sprint3/tests` — 119 tests passed
- PASS: `.venv/bin/python -m FreightForcasting.verify_capesize`
- PASS: deterministic, transfer, forecast and stochastic demos
- PASS: Python compileall
- PASS: independent stochastic oracle in the demo
- PASS: no tracked Sprint 1/2/frozen file changes detected
- PASS: migration 004 was not applied

Official S1-S10 acceptance scenarios remain NOT RUN.

### Phase 8 Readiness

NOT READY. Calibrated congestion, complete maritime tariffs, approved
joint/dependence policy, current spot rates, laycan and operational schedules
remain blockers.

<a id="phase7-5-completion-report"></a>

### Phase 7.5_ completion report

### Audit outcome

The audit identified genuine implementation gaps in cost validation and schedule propagation. Those gaps were corrected. The main remaining blockers are missing operational maritime data and approved scenario policy, not demonstrated solver arithmetic.

### Verification evidence

- `pip check`: PASS
- Sprint 3 suite: PASS after final rerun — 129 tests passed
- Frozen model checksum: PASS at `8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`
- Calibration metadata linkage: PASS
- Four demonstrations: PASS
- Compilation: PASS
- Oracle agreement: PASS
- Read-only database freight observations: 21,912
- Community market rows: 0; the CSV/validation expectation of 771 community-derived rows is a missing database-load discrepancy, not a validation-script discrepancy
- Migration 004: not applied
- Protected tracked requirements/models/notebooks: no changes detected

### Status classifications

- Software implementation readiness: **PARTIAL PASS** — bounded complete-plan stochastic functionality is implemented and independently checked.
- Synthetic acceptance-testing readiness: **PASS WITH BLOCKERS** — deterministic and stochastic fixtures can run for supported bounded cases.
- Formal Sprint 3 acceptance readiness: **NOT RUN**
- Real-world operational readiness: **BLOCKED**
- Phase 8 readiness: **NO-GO for official acceptance** until approved S1-S10 fixtures, operational data and formal governance gates are supplied.

<a id="phase8-completion-report"></a>

### Phase 8. completion report

### Scenario readiness

- PASS: 9 synthetic scenarios (S1, S3, S4, S5, S6, S7, S8, S9, S10)
- FAIL: 0
- BLOCKED: 1 (S2)
- NOT RUN: 0 synthetic executions
- Formal operational acceptance: NOT RUN for all S1-S10

The 9 PASS results demonstrate bounded synthetic software behavior only.
They do not establish real maritime feasibility or commercial savings.

### Community-derived market-index gap

The packaged CSV contains 771 valid records: 257 each for BDI, BCI and BPI.
There are no duplicate index/date rows and no invalid or non-positive values.
The verified database currently contains zero corresponding
community-derived market-observation rows.

Docker daemon access was unavailable, so disposable TimescaleDB ingestion
testing could not be executed. No verified database write was performed.

The exact proposed ingestion command and source classification are documented
in [OPERATIONAL_DATA_VERIFICATION_REGISTER.md](#docs-sprint3-operational-data-verification-register-md).

### Readiness for Phase 9

Phase 9 synthetic baseline/replay work may proceed only in clearly labelled
synthetic mode. Formal Sprint 3 acceptance, operational deployment and
real-world market replay remain blocked.

### Final regression evidence

- 140 Sprint 3 tests passed.
- Four optimization/demo commands passed.
- Acceptance runner passed.
- Python compilation passed.
- Frozen model SHA-256 remains unchanged.
- `.venv/bin/python -m FreightForcasting.verify_capesize` failed on final
  execution because the verified database was unavailable, not because of a
  model checksum or CSV/model assertion.
- The Docker daemon was unavailable for disposable TimescaleDB ingestion.

<a id="phase9-completion-report"></a>

### Phase 9. completion report

### Status

- Docker/database: BLOCKED
- Synthetic baseline comparison: PASS
- Synthetic market replay: PARTIAL
- Sensitivity analysis: SYNTHETIC ONLY
- Formal market replay: BLOCKED
- Operational savings: BLOCKED

### Executed

Baseline, replay and sensitivity commands run successfully with synthetic
labels. The independent frozen model remains checksum-verified.

### Actual results

- Sprint 3 tests: 147 passed
- Synthetic B0 cost: USD 1,030,400
- Synthetic B1 cost: USD 1,030,400
- Synthetic FreightIQ cost: USD 920,540
- Synthetic absolute savings: USD 109,860
- Synthetic percentage savings: 10.6619%
- Comparable synthetic cases: 1
- Excluded or blocked cases: formal replay blocked
- Replay origins: 3 supported historical 2025 origins
- Sensitivity parameter cases: 6
- Database-backed verification: BLOCKED by database availability

No real-world commercial savings are claimed.

<a id="phase9-evidence-reconciliation"></a>

### Phase 9 evidence reconciliation

The `USD 980,000` FreightIQ value in the original Phase 9 baseline demo was
manually supplied in `sprint3/validation/baseline_comparison_demo.py`. It was
not produced by the stochastic/transportation SCIP solver and was not
independently recalculated from complete transportation inputs.

The resulting `4.8913%` figure is therefore illustrative arithmetic only.
It must not be described as verified optimizer performance or real-world
savings. The actual reproducible deterministic demonstration selects a
Supramax candidate at USD 900,540 and is independently oracle-verified.

### Corrected model checksum

`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`

The calibration metadata references this exact digest. Git HEAD contains no
diff for the model or protected requirements/notebook artifacts.

<a id="phase10-completion-report"></a>

### Phase 10. completion report

### Status

- Typed recommendation models: PASS
- Explainability from actual deterministic solver: PASS
- Cost, runner-up and constraint explanations: PASS
- JSON response serialization: PASS
- JSON Schema validation: PASS
- Phase 9 evidence reconciliation: PASS
- Model checksum and calibration linkage: PASS
- Database-backed verification: BLOCKED
- Formal operational API readiness: BLOCKED

### Actual explainable demo

The explainable demonstration selected a synthetic Supramax direct plan for
USD 900,540. The independent oracle verified the result. Panamax was the
runner-up at USD 1,026,540.

### Final verification

- 152 Sprint 3 tests passed.
- All offline demos passed.
- Three JSON response examples and one request example passed JSON Schema validation.
- Model SHA-256: `8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`
- Calibration metadata linkage: PASS.
- Database-backed Capesize verification: BLOCKED due to database availability.

The 980,000 / 4.8913% baseline evidence is illustrative only; it was manually
supplied by Phase 9 and did not execute the actual optimizer.

<a id="phase11-completion-report"></a>

### Phase 11. completion report

Phase 11 consolidated repository evidence and corrected the baseline from
illustrative arithmetic to actual deterministic SCIP/oracle comparison.

The existing database container was started and read-only verification passed.
No verified database data or migration 004 was modified.

No commit, push or merge was performed.

## Earlier final reports

These sections preserve earlier verification snapshots. Their results do not supersede the later execution summary above.

<a id="final-verification-report-archive"></a>

### Final Verification Report

| Check | Result |
|---|---|
| pip check | PASS |
| Sprint 3 pytest suite | PASS — 153 tests |
| Database-backed Capesize verification | PASS after existing container start |
| Freight observations | 21,912 |
| Supported scenarios | 12 |
| Community market rows | 0 |
| Model checksum | PASS |
| Calibration metadata | PASS |
| Git diff --check | PASS |
| Frozen model/notebook/requirements diff | PASS |
| Synthetic acceptance | 9 PASS, 1 BLOCKED |
| Formal operational acceptance | NOT RUN |

## Final closure supplement

See the [final regression report](#final-regression-report-archive) for 167 passing
tests, per-command output, corrected oracle cases, schema validation, and
separately executed database rehearsals. This replaces any older test count
as the current evidence.

<a id="final-acceptance-report-archive"></a>

### Final Sprint 3 acceptance evidence

**Historical fixture regression: 9 PASS, S2 BLOCKED. Full original business scenarios: partial. Formal operational acceptance: 10 NOT RUN.** The original [Action Plan §9](../docs/references/FreightIQ_Sprint3_Action_Plan.pdf#page=11), [EPAM review](../docs/references/02_Team_Binary_FreightIQ_Review.md), and [frozen Phase 8 fixture](../tests/fixtures/acceptance/phase8_s1_s10.toml) govern this assessment. The [historical output](scenario_acceptance.json) is preserved. The [fresh runner](closure_acceptance/scenario_acceptance.json) reports actual execution depth; a passing pytest case is not proof that every stage ran.

| Case and goal | Current run and decision evidence | Physical / temporal / oracle coverage | Full synthetic scope |
|---|---|---|---|
| S1 Haldia neap, wait vs lighterage | Historical precomputed example selected lighterage. New independent-date-labelled synthetic physical comparison: Panamax Haldia later-tide direct, USD 729,178 vs lighterage USD 736,938.29; shortfall 2,571.43 WMT; post-transfer draft 7.8 m; book-now not a separate optimization dimension here. | Complete legs, tide timing, transfer and cost checked by SCIP and oracle; later 8.2 m tide is synthetic. | PASS for bounded new comparison; not operational. |
| S2 Haldia-region Capesize parcel | Synthetic direct Capesize rejected; no selected alternative or cost. | Actual hard dimensions; no complete transshipment candidate set, forecast, deadline or oracle result for S2. | BLOCKED |
| S3 Paradip mechanized/manual | Panamax coking coal accepted by synthetic mechanized berth; manual control rejected. No costed selection. | Compatibility enforced; distinct actual berth demurrage schedules neither supplied nor compared. | PARTIAL |
| S4 Visakhapatnam oversize | Panamax direct wins over physically rejected Capesize; selection fixture books immediately, no later options. | Physical rejection, deterministic cost, SCIP and oracle; deadline not modelled in this fixture. | PASS for the physical/selection objective |
| S5 Paradip 15% congestion over five days | Historical USD 345 precomputed objective; supplemental forecast/booking and cost reconstruction uses severe six-day wait at 15%, with USD 1,500 expected demurrage under its expressly synthetic laytime and rate. | Scenario generation, priced counted time, solver/oracle and delivery check in supplement; no alternative port. | PARTIAL |
| S6 Q90 spike with falling median | Horizon availability checked; supplemental solver can select delay using genuine supported 30/60 distributions. | Not a frozen, validated spike case with probability-of-drop and expected saving against identical constraints. | PARTIAL |
| S7 tight laycan | Forecast-driven delayed option rejected by schedule propagation; immediate booking selected in supplemental tight delivery model. | Neither separate check alone is a full combined laycan-and-delivery run. | PARTIAL |
| S8 ~40,000 t parcel | Supramax direct at Paradip selected; cost engine and oracle agree. | Does not isolate a contract deadfreight term; cost/physical comparison only. | PARTIAL |
| S9 three-day cyclone closure | Historical USD 480 precomputed expected cost; added three days to severe scenario in supplemental costed solve raises expected cost. | Scenario recomputation, deadline check and oracle; supplement does not reproduce original port closure schedule. | PARTIAL |
| S10 no feasible plan | No vessel/cost selected for Haldia; capacity and dimensions reject candidates. | SCIP and oracle now agree despite missing tide inputs; no joined physical-and-laycan example. | PARTIAL |

Where no solver-selected cost, actual booking decision, or independent deadline check was captured, none is asserted. Synthetic evidence does not resolve operational data or approved voyage assumptions.

Current operational ownership: port/terminal agents supply current allowable
dimensions and tides; marine/chartering counterparts supply voyage, vessel and
laytime parameters; the mentor approves expected business outcomes. Internal
QA owns the remaining supported synthetic scenario expansions and cannot
substitute them for external approval.

<a id="final-baseline-verification-archive"></a>

### Final baseline verification

**PASS** for the bounded deterministic demonstration. Action Plan §10 policies remain frozen. B1's correctly costed lighterage fallback is exercised with a matching explicit transfer request; the demo exits before publishing on injected independent-oracle disagreement.

| Comparable development example | B0 | B1 | FreightIQ | Savings vs baseline |
|---|---:|---:|---:|---:|
| Deterministic synthetic case | USD 1,030,400 | USD 1,030,400 | USD 920,540 | USD 109,860 (10.6619%) |
| Synthetic historical 2025-07-01 | USD 229,281 | USD 229,281 | USD 229,281 | USD 0 |
| Synthetic historical 2025-08-01 | USD 218,346 | USD 218,346 | USD 218,346 | USD 0 |
| Synthetic historical 2025-09-01 | USD 223,134 | USD 223,134 | USD 223,899 | −USD 765 |

[Replay](#cleanup-and-integrity) totals are USD 670,761 per baseline and USD 671,526 for FreightIQ (cost-weighted realized savings **−0.114%** across comparable replay cases). Booking offsets were 0, 0 and 60 days. Spot and future realized inputs come from the same synthetic Panamax Paradip exact-date series, 9,000 DMT cargo and common USD 15,000 normal-condition operating cost. Oracle-verified stochastic expected costs are kept separate from realized cost. The replay does not claim independently held-out data or real market performance; it is a bounded booking comparison, not route/class collection-wide replay. Request construction uses only the origin spot and supported forecast distributions; results use the selected observation only afterward.

Do not combine the deterministic synthetic savings with replay outcomes into a single percentage. No real-world commercial or formal baseline savings claim is supported.

The known split is 2021–2023 training, January–June 2024 iteration selection,
July–December 2024 calibration, then calendar 2025 testing. The replay dates
are post-fit but from the previously inspected synthetic test period, not an
untouched independent validation period. No model was retrained.

<a id="final-blocker-register-archive"></a>

### Final Blocker Register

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
is approved for the verified database. See the [closure register](#cleanup-and-integrity)
for responsible roles and whether coding alone can close each item.

<a id="final-regression-report-archive"></a>

### Final Sprint 3 regression report

Final pytest: **167 executed, 167 passed, 0 failed, 0 skipped**; 160 prior tests retained. The three SWIG deprecation warnings remain non-failing. The [initial run](#cleanup-and-integrity) failed S10's new oracle check because missing tide data overshadowed known hard capacity/dimension violations. The independent oracle now distinguishes those conditions. Tighter draft also exposed a floating-point equality edge; the oracle admits only numerical roundoff at the boundary. Explicitly rejected stochastic candidates with late positive-probability scenarios no longer count as mismatches merely because they were correctly rejected.

See [exact final command exits](#cleanup-and-integrity), [pytest verbose output](closure_logs/pytest.log), and [per-command logs](closure_logs). The complete requested command set ran, including pip check, compilation, forecast DB parity, all deterministic/stochastic/transfer/forecast/acceptance/baseline/explanation/replay/sensitivity demos, vessel/demurrage reference demos, port sources, transfer break-even, and dataset/index validation. The source dataset validator generated independent temporary outputs without overwriting packaged evidence. Acceptance runner exit 0 is not S2 or formal acceptance.

- [Generated contract validation](closure_logs/response_schema.log): deterministic and stochastic responses validate against Draft 2020-12 and have readiness false. Stochastic weighted scenario costs sum to USD 900,540; the total line is a subtotal. The demo's synthetic recommendation has no frozen forecast distribution because its costs are precomputed; the separate actual forecast-backed stochastic demo logs the model/calibration/feature hashes. Nonexistent binding constraints are not inferred.
- [Disposable migrations/indexes](closure_logs/disposable_database.log): SQL 001–004 and repeat of 004 succeeded; ten expected tables present. Referenced-source FK and invalid LOA checks rejected bad rows. Community index import inserted 771 once and zero on repeat; rejected an injected NaN and retained 771. The dry-run freight table count stayed unchanged; verified-corpus preservation was checked separately via read-only parity.
- [Separate research staging](closure_logs/research_staging.log): 68,337 vessel and 2,500 demurrage observations loaded, zero duplicates on repeat, orphan and duplicate keys rejected.
- [Integrity](closure_logs/integrity.log): verified database read-only; 21,912 freight observations, 1,263 BRENT rows and zero BDI/BCI/BPI; no Sprint 3 persistence or research schema deployed. Model SHA-256 and calibration linkage matched. [Capesize verifier](closure_logs/capesize.log) confirmed CSV/database parity across the 12 supported combinations, valid FKs and predictions.
- [Git](closure_logs/git_status.log): correct branch; [diff check](closure_logs/git_diff_check.log) and Git HEAD comparisons for tracked notebooks, requirements, frozen model files and calibration passed. Raw snapshots matched their manifest. Nothing was staged, committed, pushed or merged.
- [Disposable run evidence repository](closure_logs/disposable_run_repository.log):
  immutable generated recommendation snapshots stored and retrieved;
  identical repeat not duplicated, conflicting reuse rejected and outer transaction
  rollback verified. The repository has no default connection and was not used
  against the verified database.

<a id="sprint3-final-report-archive"></a>

### FreightIQ Sprint 3 Final Report

## Executive summary

Sprint 3 is complete for bounded synthetic development optimization, but
formal operational acceptance remains blocked. The repository implements
deterministic complete-plan selection, tide/transfer evaluation, frozen
forecast integration, bounded stochastic selection and versioned explainability
serialization.

## Verified state

- 160 tests passed after the dataset extension (153 original and seven new).
- Phase 11 target suite includes new stochastic explainability coverage.
- Database-backed Capesize verification PASS against the already-running verified container (read-only).
- 21,912 freight observations.
- 12 supported forecasting scenario combinations.
- Frozen model checksum verified.
- Synthetic S1-S10: 9 PASS, 0 FAIL, 1 BLOCKED.

## Genuine baseline evidence

The final baseline demo executes B0, B1 and the actual deterministic SCIP
solver against identical synthetic obligations. Actual output is:

- B0: USD 1,030,400
- B1: USD 1,030,400
- FreightIQ: USD 920,540
- Absolute savings: USD 109,860
- Percentage savings: 10.6619%

This is synthetic evidence only. The older manually supplied USD 980,000 and
4.8913% result is not used as verified optimizer performance.

## Known limitations

- S2 blocked by missing Dhamra data and unsupported forecast mapping.
- Database community index rows remain absent.
- Formal S1-S10 operational acceptance is not run.
- Multi-cargo global MILP and full route generation are not implemented.
- Replay is only synthetic historical forecast generation, not a complete realized-market replay.

## Readiness

- Software development: PASS
- Deterministic correctness: PASS for bounded candidates
- Stochastic correctness: PASS for bounded candidates
- Synthetic acceptance: 9 PASS / 1 BLOCKED
- Verified baseline: synthetic PASS
- Formal Sprint 3 acceptance: BLOCKED
- Database persistence: disposable staging PASS; verified deployment blocked pending approval
- Sprint 4: not implemented in this extension
- Operational deployment: BLOCKED

## Dataset extension

Research processing and development-only loader checks **PASS**. The vessel
snapshot yielded 11,727 screened rows and 174 quarantined dry-bulk rows, with
zero operational candidates. The demurrage snapshot yielded 2,500 screened
rows and 1,823 implied rate observations, with zero verified contractual rates.
Neither snapshot contains lighterage tariffs. S2 remains blocked and formal
operational acceptance was not run. See the [integration report](#dataset-extension)
and [post-dataset regression](POST_DATASET_REGRESSION_REPORT.md) for evidence.

## Final closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) supersedes earlier readiness
counts: 167 tests pass, but 9 fixture passes are not 9 full formal acceptances.
S2 remains blocked; no formal operational case was executed. Public tariff and
design references are research context. Disposable DDL and index ingestion passed;
neither was applied to the verified database.

## Technical documentation and closure evidence

The sections below preserve earlier technical designs and historical results. Their historical acceptance, test counts and readiness claims do not supersede the latest results above.

<a id="docs-sprint3-acceptance-execution-depth-md"></a>

### Acceptance Execution Depth

### Acceptance Execution Depth

| Scenario | Physical | Tide/Transfer | Forecast | Joint | Scenario Cost | SCIP | Oracle |
|---|---|---|---|---|---|---|---|
| S1 | Component | Transfer fixture/precomputed | No | No | Precomputed | Synthetic stochastic | Yes |
| S2 | No | No | No | No | No | No | No |
| S3 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S4 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S5 | No | No | No | No | Precomputed | Stochastic | Yes |
| S6 | Schedule/booking component | No | Frozen adapter | No | No | No | No |
| S7 | Schedule component | No | Frozen adapter | No | No | No | No |
| S8 | Deterministic | No | No | No | Deterministic | Deterministic | No |
| S9 | No | No | No | No | Precomputed | Stochastic | Yes |
| S10 | Deterministic | No | No | No | Deterministic | Deterministic | No |

"Precomputed" stages are not classified as independent end-to-end acceptance
coverage. S2 is blocked.

<a id="docs-sprint3-acceptance-test-methodology-md"></a>

### Acceptance Test Methodology

### Acceptance Test Methodology

Official S1-S10 definitions remain unchanged. Synthetic fixtures use only
explicitly labelled test values and are isolated from operational
configuration.

Each scenario is executed through:

1. Fixture loading and checksum.
2. Bounded complete-candidate generation.
3. Physical and temporal validation.
4. Freight/congestion scenario generation.
5. Expected-cost calculation.
6. SCIP selection.
7. Independent exhaustive verification.
8. Frozen expected-business-behaviour comparison.

A synthetic PASS establishes software behavior only. It does not establish
formal Sprint 3 acceptance or operational readiness. An infeasible outcome is
PASS only when the scenario's approved business outcome is infeasible and the
solver/oracle return reasoned rejection.

<a id="docs-sprint3-baseline-methodology-md"></a>

### Baseline Methodology

### Baseline Methodology

#### Frozen policies

B0 uses the exact proposed policy: book at the decision-origin spot rate,
always Panamax, always Paradip, direct mode, offset zero, no tide or
lighterage optimization. It is infeasible if its fixed Panamax/Paradip choice
violates applicable synthetic constraints.

B1 uses the largest vessel class allowed by the supplied port draft, books
immediately, and uses lighterage only as the draft-violation rule requires.
It does not use future realized freight.

FreightIQ may optimize across supplied complete candidates. B0 and B1 costs
and FreightIQ costs are comparable only when the same cargo obligation,
cost basis, deadline and synthetic accounting convention apply.

All Phase 9 numbers are synthetic and indicative. Savings are arithmetic
comparisons only, not real-world commercial savings.

B1 still prefers the largest direct draft-compatible candidate. When there is
no direct candidate, an explicit, matching lighterage request may be evaluated
using the existing physical and transfer-cost checks. Its mother-leg spot rate
must match B1's immediate USD/DMT spot rate. An absent, infeasible or uncosted
transfer does not produce baseline savings.

<a id="docs-sprint3-booking-time-optimization-md"></a>

### Booking Time Optimization

### Booking-Time Optimization

Supported alternatives are now, +30 days and +60 days. Now requires an
explicit provenance-labelled spot rate. The 30/60 alternatives use the frozen
adapter and only supported historical origins.

Booking date, vessel availability, loading window, laycan, departure,
estimated arrival and delivery deadline remain distinct schedule fields.
Future booking delay must revalidate physical and temporal constraints.

<a id="docs-sprint3-congestion-and-demurrage-model-md"></a>

### Congestion And Demurrage Model

### Congestion and Demurrage Model

Congestion scenarios are separate from tide waiting, sailing time and
unloading. Each applicable port/berth set has probability weights summing to
one. The repository has no calibrated congestion delay distribution.
S5's 15% >5-day condition remains a research/acceptance reference only.

Demurrage is recalculated by scenario:
`max(0, counted time - allowed laytime) * contractual demurrage rate`.
Waiting and unloading enter laytime only when the contract explicitly says so.
Waiting hire and demurrage are not both charged without a commercial
justification.

<a id="docs-sprint3-database-schema-md"></a>

### Database Schema

### Sprint 3 Database Schema

#### Status and migration boundary

`Data Collection/04_Database/sql/004_sprint3_optimization.sql` is a revised,
provisional additive proposal aligned with Action Plan §6.2 (p. 7) and the
physical/stochastic model in §§6.3-6.6 (pp. 7-9). It has **not** been applied
to the verified database on port 55433. It contains no production seed rows.
Final source approval, retention, backup and rollback review remain required.

The repository contains Sprint 1 migrations `001_schema.sql`,
`002_seed_berths_research.sql` and `003_extend_derived_distance_proxies.sql`.
The local next number is 004. The Action Plan calls its new file
`005_sprint3_schema.sql`; this naming difference is recorded rather than
renumbering the existing local migration sequence.

#### Existing canonical entities

The migration references and does not recreate or copy:

- `data_sources` — source registration and provenance.
- `ports` — canonical port identity.
- `berths` — canonical berth and its parent port.
- `trade_lanes` — canonical route, commodity and vessel-class scenario.

Forecast rows link to `trade_lanes.lane_id`; port/berth constraints link to
the existing master IDs. Do not copy route/port/berth master fields into new
reference tables. Port/berth parent consistency and route/vessel/commodity
consistency must be checked by the repository layer.

#### Proposed additive tables

| Table | Contents and integrity rules |
|---|---|
| `vessel_specs` | Effective-dated vessel/class specs: DWT range, LOA, beam, light/laden/max draft, usable capacity, TPC, speed, fuel use and daily cost/currency. Numeric physical values are positive; DWT min cannot exceed max; light draft must be below laden draft; daily cost and currency are both present or both absent. Each row has source ID/reference, data type, verification status and source tag. Nullable fields allow incomplete research records but do not make a candidate feasible. |
| `port_constraints` | Exactly one existing port or berth; generic constraint code/value/unit plus typed draft, LOA, beam, DWT, berth type and commodity-permission fields. Sourced, effective-dated and status-tagged. Partial unique indexes avoid same-scope duplicate sourced constraints. |
| `tide_windows` | Exactly one port or berth, start/end timestamps, optional slot ID/duration, spring/neap type, allowable draft, tide height/datum and source/status. Requires `end > start`; if slot duration is given it cannot exceed window duration. Missing allowable draft is not unrestricted draft. |
| `transfer_options` | Lighterage/transshipment service path with canonical origin/intermediate/destination port FKs, named transfer location (for example a sourced anchorage), capacity, throughput, loss fraction, delay, effective period and provenance. Transshipment requires an intermediate port. Does not create Dhamra or Sandheads master data. |
| `cost_parameters` | Nonnegative amount, explicit currency and unit basis scoped to exactly one port, berth, trade lane or transfer option. Supports freight/voyage/bunker/port/handling/demurrage/waiting/transfer codes without embedding tariff defaults. |
| `scenario_definitions` | Versioned canonical JSON scenario with SHA-256, source, tag and type (`stochastic`, `acceptance`, `baseline`, `stress`). Only stochastic records have a probability weight; acceptance and baseline definitions have none. |
| `congestion_scenarios` | Delay in days and throughput multiplier for exactly one port or berth, linked to a scenario definition and source. Complete probability sets are validated by application logic. |
| `forecast_distributions` | Canonical lane FK, as-of/target dates, horizon 30/60, positive ordered Q10/Q50/Q90, `USD/DMT`, target/index type, model/calibration/feature digests, model version, provenance, verification status and source tag. Check target date equals as-of plus horizon. |
| `optimization_runs` | Run UUID/status/type (optimizer or B0/B1/replay), request/input/provenance snapshots, scenario version, objective rule/value/currency, solver/model/Git identity, binding constraints, runner-up, result summary and error. |
| `optimization_results` | Ordered result rows for vessel/berth/lane, optional forecast/scenario/transfer FKs, direct/lighterage/transshipment mode, booking offset 0/30/60, quantity/unit, expected cost/currency/basis and explanation JSON. Transfer FK is required for transfer modes and absent for direct mode. |

`optimization_results.berth_id` resolves its parent port through the canonical
`berths` row. It does not duplicate `port_id`.

#### Provenance and constraints

- Every persisted reference/scenario/cost/transfer/forecast row requires an
  existing `data_sources` key, source record reference, data type, verification
  status and source tag.
- Source tags distinguish `verified`, `research_stage`, `review_value`,
  `assumed`, `synthetic`, `derived_proxy` and `missing`; a tag does not itself
  make a record eligible.
- `ON DELETE RESTRICT` protects lineage and historical results.
- DDL enforces positive dimensions/rates/quantities, nonnegative costs/delays,
  valid currency form, quantile ordering, supported horizon, date ranges,
  mode/unit/type enumerations and digest format.
- No migration defaults, seed values or inferred port/vessel constraints are
  introduced.
- Sum of weights per stochastic set/version, completeness of congestion
  distributions, port/berth parent consistency, source freshness and
  operational eligibility require application-level checks.
- Joint freight/congestion scenario probabilities are not stored/derived
  until the dependence policy is approved.

#### Requirements review and limitations

Compared with the original nine-table draft, the revised proposal:

1. Adds vessel inputs needed by Action Plan §6.2 (`DWT min/max`, light/laden
   draft, TPC, speed, fuel and daily cost).
2. Adds typed port/berth dimensions, berth type and commodity permission for
   C4/C8.
3. Adds tide slot/type/duration fields for C5 and the Haldia/Sandheads
   tradeoff.
4. Adds `transfer_options` plus transfer-scoped costs for lighterage and
   Dhamra transshipment capacity/delay/loss/cost.
5. Allows acceptance/baseline scenario definitions without fictitious
   probabilities while retaining a weight for stochastic definitions.
6. Stores congestion delay in days, explicit forecast target/model version,
   booking offset, baseline run type, objective details, binding constraints,
   runner-up and Git identity.

The schema cannot supply missing operational data. Haldia design draft and
present depth remain different from allowable draft; Dhamra and current
date-specific tides remain absent; no values are seeded. Existing berth
records are research-stage and partially verified.

#### Disposable-database validation evidence

The complete applicable Sprint 1 initialization path was executed on a
dedicated disposable TimescaleDB: `001_schema.sql`, route configuration
ingestion (7 candidate routes), `002_seed_berths_research.sql` (13 berth
rows), `003_extend_derived_distance_proxies.sql` (0 additional rows for this
fixture), then revised `004_sprint3_optimization.sql` twice.

Both migration executions succeeded. The final schema contains 10 Sprint 3
tables; the public schema has 207 PostgreSQL constraints. All ten Sprint 3 tables contain zero
seed rows. The disposable container used a tmpfs data directory and was
stopped/removed after validation. The verified database was not connected to
by the migration test. A subsequent read-only check of the verified database
still found 21,912 freight observations across 12 scenarios and no Sprint 3
tables.

The final Phase 2.5 report records actual command outcomes and whether the
disposable-database check was executed.

<a id="docs-sprint3-data-gap-analysis-md"></a>

### Data Gap Analysis

### Sprint 3 Data Gap Analysis

#### Current evidence

The Sprint 3 Action Plan and EPAM review are now readable and transcribed in
[REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md). The Action Plan
is labelled draft v1.0 for team/mentor review and marks several values
`[Verify]`; its final approval is not evidenced in the PDF.

Sprint 1/2 provide a provenance-aware PostgreSQL/TimescaleDB schema,
candidate route and berth references, and a frozen probabilistic forecast.
They do not constitute an operational vessel/port/cost dataset:

- The verified database has 21,912 freight observations across 12 scenarios.
  Targets are synthetic; BDI/BPI inputs are synthetic proxies.
- The frozen model supports 12 trained route/vessel/commodity combinations
  and only 30/60-day horizons, with ordered positive Q10/Q50/Q90 in `USD/DMT`.
  Capesize-Haldia remains unsupported.
- Four synthetic Capesize series cover Paradip and Visakhapatnam. The Action
  Plan's older dependency inventory says no Capesize model and proposes a
  BCI/BPI proxy; the current model uses no BCI input. This mismatch is
  documented, not "resolved" by changing the model or fabricating forecasts.
- Strict Sprint 2 serialized-booster equality remains failed; observed
  real-market validation remains blocked.
- The repository berth snapshot has 13 rows, all `partially_verified`.
  Haldia draft is intentionally NULL in the database; its design draft and
  present depth are not current allowable drafts.
- Existing route/berth configuration has assumed or derived values and does
  not establish navigational distances, actual fixtures or port permission.

See [REFERENCE_DATA_CATALOG.md](#docs-sprint3-reference-data-catalog-md) and
[SPRINT3_READINESS_REPORT.md](../../verification_output/SPRINT3_READINESS_REPORT.md).

#### Required data inventory and gaps

| Domain | Available evidence | Required by plan | Gap / use decision |
|---|---|---|---|
| Forecast rates | Frozen Q10/Q50/Q90; synthetic `USD/DMT`; 12 combinations; 30/60-day horizons. | Exact scenario key, as-of/target dates, quantiles, digests and supported current rate for `beta=0`. | Reuse frozen inference only. Reject unsupported tuple/horizon and missing current rate. No Capesize-Haldia forecast or inferred route mapping. |
| Vessel classes | Action Plan typical ranges: Capesize 120k-200k DWT/16-18 m laden draft; Panamax 60k-80k/12-14.5 m; combined Supramax/Handymax 35k-60k/10-12.8 m. | Candidate-specific DWT, usable capacity, light/laden draft, LOA, beam, TPC/hydrostatics, speed, fuel use and daily cost. | Plan values are `[Verify]` review ranges, not vessel profiles; Supramax/Handymax values cannot be split. Repo's 150k DWT/120k cargo Capesize inputs are synthetic research scenario assumptions only. |
| Port / berth | 13 partially verified berth rows with some published reference draft/LOA/cargo type; source citations. | Current/effective allowable draft, LOA, beam, berth type, commodity permission, availability, channel/UKC and tide conditions. | Haldia design draft/current depth not allowable draft; beam missing; Paradip/Vizag limits conditional; Dhamra port/berth absent. |
| Tide / waiting | Plan scenario S1 fixes 7.8 m for its neap-tide case; illustrative +0.7 m spring increment is marked `[Verify]`. | Date-specific spring/neap windows, at least six Haldia/Sandheads slots, allowable draft, datum, arrival/waiting and source. | No real tide windows or schedule. Do not materialize 7.8 m as a general limit or +0.7 m as observed. |
| Distances / voyage | Existing candidate lanes and derived proxy distances; route IDs and synthetic cargo examples. | Verified sailing distances for lanes in scenarios, ETA from speed and routing, bunker inputs. | Distances are not verified navigation tracks. Plan DM-5 requires route-lane replacement or explicit warnings; no route evidence for each acceptance case. |
| Cargo | Scenario plan supplies coking coal in S2, coal/berth behavior in S3, and approximately 40,000 tonnes in S8. | Exact quantity, commodity, origin/destination, WMT/DMT, moisture basis, laycan, split/shortfall rules and discharge rate. | Most fields unspecified. S8 unit/moisture basis unspecified. No moisture data; refuse WMT-to-DMT cost conversion without a measurement and basis. |
| Handling / transfer | Plan names Sandheads lighterage and Dhamra transshipment. | Transfer location/path, compatible barges or vessels, capacity, throughput, loss, delay, weather limits and tariff. | No service, capacity, loss or tariff records; Dhamra berth reference missing. |
| Costs | EPAM broad demurrage range USD 20k-40k/day; existing Capesize research README contains illustrative hire/fuel/port sensitivities. | Approved per-port/berth demurrage, laytime, waiting, vessel hire, ocean freight, port dues, handling, bunkering, transfer and currency policy. | Review range is not tariff. Repository cost sensitivities are explicitly assumptions and must not be used as approved production costs. |
| Congestion | Action Plan S5: Paradip delay >5 days at 15%; §6.6 examples normal/moderate/severe. | Complete effective-dated per-port delay distributions with probabilities summing to one. | One stress condition only; other values and calibration source absent. |
| Joint stochastic policy | Q10/Q50/Q90 weights 0.3/0.4/0.3, sum 1.0, expressly set by Plan. | Joint rates/congestion weights and an approved dependence assumption. | Plan says "crossed" but does not state independence. Do not multiply marginal weights or compute expected cost until joint policy and complete congestion inputs are approved. |
| Scenario fixtures | Exact S1-S10 business logic is transcribed. | Numeric inputs sufficient to test outcomes and an independent oracle. | IDs and expected logic exist, but most quantities, routes, candidates, tariffs, windows and numeric expected outcomes are missing. |
| Baseline | Plan specifies B0/B1 and common synthetic 2022-2025/10-case comparison. | Frozen baseline implementation and same inputs/cost basis across strategies. | No historical real costs/tariffs. Results must remain indicative and synthetic; no savings number before implementation. |
| Data governance | Existing `data_sources`, ingestion runs, validation results and provenance notes. | Source ID, reference, tag, status, effective date, capture/as-of time and snapshot identity per input. | Reuse existing source table; no source rows or operational data should be seeded by migration. |

#### Probability and expected-cost semantics

The Action Plan explicitly chooses discrete point weights:

`E_3pt[R] = 0.3 * Q10 + 0.4 * Q50 + 0.3 * Q90`

The weights sum to 1.0, but this is an expected value only under that
three-point approximation. It is not a statistically established mean of the
forecast distribution. Quantile labels do not imply those weights. Similarly,
the congestion condition in S5 (15% probability for >5 days) does not define a
full congestion distribution. The Action Plan never states independence
between freight and congestion; a Cartesian-product probability model remains
blocked until joint dependence is approved.

#### Reference and provenance tiers

1. **Verified operational input:** current, primary-source-backed, within
   effective dates and approved verification state. None of the current
   vessel/tide/cost/transfer evidence qualifies as a complete production set.
2. **Research-stage reference:** source identified, but conditional, partial,
   stale, or awaiting marine verification. Existing berth values and Plan
   class ranges belong here; they cannot alone prove feasibility.
3. **Assumed/synthetic sensitivity:** explicit synthetic test-only inputs
   with unit/source/assumption tag. Do not describe as an actual voyage,
   tariff, forecast of observed market, or recommendation.
4. **Missing, stale, conflicting or unsupported:** return a field-specific
   `blocked_data`, `unsupported` or `infeasible` result; do not omit a hard
   constraint or substitute a default.

#### Required evidence to close blockers

- Approval of the draft Action Plan and resolution of its cross-sprint
  mismatch with the current frozen Sprint 2 model.
- Current port-authority/marine evidence for allowable draft, tide windows,
  channel/UKC, berth limits, cargo permissions and availability at the
  selected date.
- Source-backed vessel particulars and usable cargo capacity in actual
  loading condition.
- Dhamra port/berth and transfer service evidence, plus Sandheads lighterage
  capacity, schedule, weather limits, loss and cost.
- Effective tariffs/charter terms for freight, demurrage, laytime, waiting,
  handling, port dues, bunker and transfer costs.
- Complete congestion distributions and approved joint-dependence policy.
- Cargo weight and moisture data/basis for WMT inputs.
- Numeric fixture inputs for each acceptance scenario and an approved
  no-feasible/unserved-demand policy.
- Frozen B0/B1 definitions and common baseline/replay cost inputs.

The revised additive migration is documented in
[DATABASE_SCHEMA.md](#docs-sprint3-database-schema-md). It was not applied to the verified
database.

#### Phase 4 deterministic development evidence

The bounded single-cargo direct-shipping selector and its independent
brute-force checker are implemented in `sprint3/optimization/optimization/solver.py` and
`sprint3/optimization/independent_verification/oracle.py`. This does not close any operational data gap:

- The optimizer requires explicit candidate rates and units, but no
  production freight, port, handling, waiting, demurrage, bunker or hire rates
  are currently available.
- The CLI and solver/oracle tests use isolated synthetic vessel/port fixtures
  and synthetic cost schedules. Those fixtures are not source evidence and
  cannot support a booking, savings estimate or operational feasibility
  claim.
- Existing missing moisture/basis data still blocks any WMT-to-DMT cost
  conversion unless a test explicitly labels the supplied moisture as
  synthetic.
- The implemented direct-only model does not resolve missing transfer service,
  tide timing, laycan/ETA, stochastic congestion, joint-probability, booking
  timing or B0/B1 baseline inputs.
- Official S1-S10 scenarios remain incomplete and unexecuted; passing bounded
  development tests does not count as acceptance.

Operational optimization remains blocked until the source data and governance
gaps above are closed and the Action Plan baseline is approved.

#### Phase 5 deterministic tide/transfer implementation

Phase 5 adds evaluators for explicit tide windows, waiting/demurrage,
single-operation lighterage and two-leg transshipment, plus a bounded
complete-plan selector and independent checker. This is executable logic,
not new maritime evidence. It does not close any operational gap:

- Tide slots, allowable drafts, transit/handling durations and timestamps are
  explicit synthetic inputs; no tide schedule or prediction source has been
  added.
- Waiting and demurrage formulas require explicit contract terms and rates;
  no verified port-specific laytime, waiting or demurrage schedule is
  available.
- Lighterage fixtures do not establish a real Sandheads service, capacity,
  throughput, loss, weather limit or tariff.
- Transshipment fixtures do not establish a Dhamra berth, service,
  availability, throughput, storage terms or tariff.
- The candidate selector receives complete precomputed plans. It does not
  derive voyage ETA, optimize booking/laycan, generate routes or solve the
  full Action Plan C1-C9 model.
- The independent oracle verifies internal consistency of supplied plans,
  not the truth or operational currency of source records.
- Sprint 2 forecasts, stochastic congestion/joint probabilities, B0/B1
  baselines and official S1-S10 acceptance remain unimplemented or unrun.

All Phase 5 tests and demonstration values are synthetic development
evidence. Operational readiness remains blocked by Action Plan approval,
primary-source marine data and effective commercial terms.

#### Phase 6 forecast integration evidence

The existing frozen Capesize-inclusive bundle is now integrated through a
typed adapter. It supports exactly 12 verified research snapshot tuples and
30/60-day horizons. The 2025-09-01 integration origin is historical
retrospective evidence, not a current freight forecast.

The adapter does not close source or operational gaps:

- Forecast observations and BDI/BPI inputs remain synthetic.
- Q10/Q50/Q90 are model outputs for synthetic test data, not calibrated
  market uncertainty guarantees.
- Vessel particulars, ports, berths, tides, transfer services and commercial
  rates remain synthetic or missing.
- The adapter correctly rejects unsupported exact tuples; it does not create
  a physical route or forecast for Haldia/Dhamra/unknown combinations.
- Complete congestion distributions and freight/congestion dependence policy
  remain absent.

  ## Phase 8 data status

  The community BDI/BCI/BPI CSV contains 771 valid community-derived rows,
  257 per index. The verified database contains zero corresponding rows.
  The CSV is not official or independently approved market data. Verified
  database ingestion remains blocked pending approval. S1-S10 synthetic
  fixtures are separated from operational configuration.

#### Phase 7 status

Phase 7 adds synthetic domain validation, Cartesian joint generation only
when independence is explicit, supplied-joint support, scenario demurrage,
booking alternatives and a bounded SCIP candidate selector. It does not close
any operational data gap or make congestion or spot-rate assumptions.
- WMT cargo conversion remains possible only with explicit moisture.

Phase 6 demonstrates Q50 deterministic freight selection only. It does not
establish shipping profitability, operational feasibility, or acceptance.

#### Additional dataset evidence

The vessel CSV adds screened candidate research records, not verified LOA,
light/laden drafts, hydrostatics/TPC or usable cargo capacities. The demurrage CSV
adds reported claim amounts and durations plus implied rates, not contractual
rates, counted laytime, congestion observations or joinable voyage evidence.
The source, license and approval gaps remain open for both. Neither contains
lighterage tariffs. S2 remains blocked by Dhamra berth, route, transfer, cost
and forecast requirements. See the [integration report](#dataset-extension).

#### Sprint 3 closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](#cleanup-and-integrity) record
current statuses. Published [transfer charge components](#docs-sprint3-lighterage-model-md)
and [Dhamra design references](#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

<a id="docs-sprint3-deterministic-milp-md"></a>

### Deterministic Milp

### Sprint 3 Deterministic Direct-Shipping MILP

#### Implemented phase boundary

Phase 4 implements a bounded single-cargo, direct-shipping plan selector using
OR-Tools MPSolver with SCIP. It is not the complete Action Plan model: no
stochastic freight/congestion scenarios, booking-time choice, laycan/ETA
calculation, tide-slot optimization, lighterage/transshipment, baseline replay,
or S1-S10 acceptance execution is included.

Primary implementation:

- [`sprint3/optimization/optimization/solver.py`](../optimization/optimization/solver.py)
- [`sprint3/optimization/cost_and_uncertainty/cost_calculator.py`](../optimization/cost_and_uncertainty/cost_calculator.py)
- typed records in [`sprint3/optimization/cargo_request/schemas.py`](../optimization/cargo_request/schemas.py)
- independent exhaustive checker in [`sprint3/optimization/independent_verification/oracle.py`](../optimization/independent_verification/oracle.py)

#### Decision model

Let `i` be one supplied direct vessel-port-berth-tide candidate with
independently recalculated deterministic cost `C_i`.

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

The exactly-one equality is added only when at least one candidate has a
revalidated physically feasible plan and complete cost schedule. The solver
creates exactly one binary variable per such candidate. Physical
infeasibility, unsupported source data, and missing cost data are retained as
rejected options with reasons; they are not assigned a fake objective value.
If no candidate can be selected, the result distinguishes infeasible,
insufficient-data, unsupported, invalid-input and solver-unavailable states.

Before model creation, the implementation reruns the Phase 3 direct physical
evaluator against the request date and source records. Operational mode
requires verified, effective-dated vessel, port, berth, tide (if used), and
cost records. Development mode accepts only verified or clearly synthetic
records. The optimization result carries feasible candidate IDs, rejected
candidates, selected plan, line-level cost, solver version, bound, gap,
candidate counts, and diagnostics.

#### Objective costs and units

The objective consumes only explicit direct cost lines. Freight must be
`<currency>/DMT`; port/call and daily/tonne charges retain their declared unit.
WMT-to-DMT conversion requires supplied moisture. The model performs no FX
conversion. Freight-included bunker/vessel-hire/other items are shown as
included with zero incremental cost to prevent double counting.

The objective value is deterministic for the supplied cost schedule. It is not
an expected value derived from Q10/Q50/Q90 and is not a forecast of market
prices. Quantile scenario weights are intentionally not consumed in this
phase.

#### Status, ties, and diagnostics

SCIP's statuses are preserved; an incumbent without an optimality certificate
is reported as `FEASIBLE`, not `OPTIMAL`. Equivalent candidates within the
configured numerical tolerance are exposed. A lexicographic candidate-ID
rule picks a stable representative among equivalent optima without changing
the cost objective. The exact selected candidate remains an actual optimum
within that tolerance.

The solver reports raw backend status, SCIP version, solve duration, model
variable/constraint counts, objective/best bound/gap where available, feasible
IDs, tie rule, and candidate rejection reasons. It does not claim optimality
on `NOT_SOLVED`, and does not substitute another backend if SCIP is absent.

#### Inputs and outputs

`DeterministicOptimizationInput` carries one cargo request, candidate plans,
evaluation date, validation mode and currency. Each `CandidatePlan` includes
vessel/port/berth/tide records, source classification, physical feasibility
evidence, and candidate-specific `CandidateCostInput`. `prepare_direct_candidate_plans`
enumerates the physical combinations and attaches matching cost schedules.

The `OptimizationResult` and `OptimizationDecision` dataclasses are a typed
contract, not an HTTP API. The runnable JSON demonstration is:

```sh
.venv/bin/python -m sprint3.validation.deterministic_demo
```

It intentionally reads isolated synthetic fixtures, reports line costs and
maximum intake, shows a rejected beam-limit candidate, and verifies the result
with exhaustive enumeration. It declares that no official S1-S10 scenario
was run.

#### Acceptance and test strategy

The Phase 4 tests cover cost conversion, missing-vs-zero rates, inclusion,
candidate filtering, exactly-one model structure, deterministic ties, solver
unavailability, operational rejection, physical revalidation, independent
oracle comparison, four vessel/port classes and fixed-seed bounded candidate
sets. These are synthetic implementation tests, not the ten official
acceptance scenarios. No operational readiness or commercial saving is
claimed.

#### Dependencies and limits

Uses the already pinned OR-Tools SCIP package and standard-library dataclasses,
math, and date handling. No dependency manifest or database migration was
changed. Migration 004 is not applied. The model is limited to one indivisible
cargo and one direct option; split cargo, capacity allocation across multiple
parcels, lighterage, transshipment, stochastic expected cost and booking-time
tradeoffs remain future work.

<a id="docs-sprint3-direct-cost-model-md"></a>

### Direct Cost Model

### Sprint 3 Deterministic Direct Cost Model

#### Status and scope

This implementation calculates one direct candidate's transparent deterministic
cost for bounded development cases. It does not calculate forecast scenario
expectations, lighterage/transshipment costs, a route/booking decision, or
commercially valid prices. Rates in the demonstration and tests are synthetic.
The source Action Plan remains a draft and its `[Verify]` values are not
operational inputs.

Implementation: [`sprint3/optimization/cost_and_uncertainty/cost_calculator.py`](../optimization/cost_and_uncertainty/cost_calculator.py)
and typed inputs/results in [`sprint3/optimization/cargo_request/schemas.py`](../optimization/cargo_request/schemas.py).

#### Formula

For each supplied rate line `j`:

```text
cost_j = rate_j * billable_quantity_j
direct_total = sum(cost_j)
```

The candidate cost schedule must explicitly provide all five categories:

| Cost code | Required rate basis | Billable quantity |
|---|---|---|
| `freight` | `<currency>/DMT` | Dry metric tonnes |
| `port_charge` | `<currency>/call` or `<currency>/voyage` | One call/voyage |
| `handling` | `<currency>/WMT`, `<currency>/DMT`, or `<currency>/tonne` with explicit WMT/DMT basis | Explicit cargo basis |
| `waiting` | `<currency>/day` | Explicit waiting days |
| `demurrage` | `<currency>/day` | Explicit demurrage days |

An explicitly supplied zero rate or zero days is valid; omission is not zero.
Other supported direct additions are port dues, bunker, vessel hire, voyage and
other charges. Rates with a daily quantity require the corresponding explicit
quantity. Non-cargo `USD/tonne` charges require a cargo quantity basis if they
are intended to be cargo-linked; fuel quantities are not inferred.

#### WMT/DMT and freight

Vessel capacity and draft use wet tonnes, while freight is charged per dry
tonne. With measured moisture `M` as a wet-mass percentage:

```text
DMT = WMT * (1 - M/100)
WMT = DMT / (1 - M/100)
```

The arithmetic rejects missing moisture whenever conversion is required. A
DMT-only schedule can be calculated for a DMT cargo without inferring WMT;
physical feasibility may still be blocked if the vessel intake check needs a
wet mass. The `CostBreakdown` preserves original basis and quantity, converted
WMT/DMT where known, moisture, currency, rate units and line provenance.

#### Inclusion and double counting

`bunker` and `vessel_hire` records must state whether the freight rate already
includes the charge. An included charge remains visible in the breakdown with
zero incremental amount. An `other` charge also requires an explicit
inclusion flag. No price is inferred, and no currency conversion is performed.

#### Rejection behavior

Missing required codes, missing billable quantities, missing required moisture,
unsupported codes/units, duplicate codes and currency mismatch are errors or
explicit candidate cost-data rejections. The solver does not turn them into a
zero-cost candidate. Numerical inputs must be finite and nonnegative.

#### Dependencies and verification

No new package is used. Calculations rely on Python's standard library and the
existing typed WMT/DMT conversion interface. Tests hand-calculate
WMT-to-DMT freight, verify explicit zero versus missing charges, test included
bunker behavior, and ensure the direct result preserves its decomposition.
The oracle independently recomputes candidate costs without calling this
module.

#### Limitations

- No verified port, handling, waiting, demurrage, bunker or vessel-hire rates
  have been supplied.
- These deterministic charges are not the Action Plan's stochastic
  expected-cost formulation.
- No FX conversion, tax, laytime derivation, or tariff effective-date joining
  is inferred.
- Synthetic rates are test-only and cannot support an operational booking or
  savings claim.

<a id="docs-sprint3-environment-setup-md"></a>

### Environment Setup

### Sprint 3 Environment Setup

#### Runtime and dependencies

The tested environment is project-local Python 3.13.17 on macOS ARM64. Keep
the existing base requirements intact and install Sprint 3 additions from the
separate manifest:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r sprint3/requirements.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q sprint3/tests
```

`sprint3/requirements.txt` pins OR-Tools `9.15.6755` and pytest `9.2.0`.
Pre-install binary resolution selected the CPython 3.13 macOS ARM64 OR-Tools
wheel. The OR-Tools release requires `absl-py>=2.0.0`, `immutabledict>=3.0.0`,
`numpy>=2.0.2`, `pandas>=2.0.0`, `protobuf>=6.33.1,<6.34`, and
`typing-extensions>=4.12`. The existing pinned NumPy/Pandas versions met those
requirements; the resolver did not change any package pinned in
`requirements.txt`. `pip check` reported no broken requirements.

TOML is used for config templates because Python 3.13 includes `tomllib`.
PyYAML and Pydantic are not necessary for this initial interface/config scope
and are not added as Sprint 3 dependencies.

#### SCIP verification

SCIP is selected explicitly; no backend fallback is allowed. Check it with:

```bash
.venv/bin/python -c 'from ortools.linear_solver import pywraplp; solver = pywraplp.Solver.CreateSolver("SCIP"); assert solver is not None; print(solver.SolverVersion())'
```

Phase 2 observed `SCIP 10.0.0 [LP solver: SoPlex 8.0.0]`. The tests also solve
a small integer model with optimum `x=2`, `y=1`, objective `10`. License
review remains required before production deployment.

#### Forecast regression

The database-backed Sprint 2 verifier is read-only. With the verified
TimescaleDB container running and a valid repository-local `.env`, run:

```bash
.venv/bin/python -m FreightForcasting.verify_capesize
```

Do not print, copy, or commit `.env` contents. Phase 2 ran this verifier
successfully: it validated eight foreign-key constraints, one successful
Capesize import, 24 expanded and 480 legacy predictions, and DB/CSV,
supervised-target, chronological-split and point-in-time equivalence.

#### Disposable migration test

The verified database is not a migration test target. To test SQL, use a
separate disposable PostgreSQL/TimescaleDB database with no persistent data
volume, apply the existing base schema, then apply `004_sprint3_optimization.sql`.
Bind only to loopback, use no production credentials/data, confirm table and
constraint creation, and remove only the disposable process after testing.
Phase 2 applied the migration twice in such a separate database on port
`55434`; the test DB had no persistent mount and received no input rows.

Do not stop, delete, recreate or alter the verified database volume as part of
dependency or migration checks.

<a id="docs-sprint3-explainability-model-md"></a>

### Explainability Model

### Explainability Model

Explainability is derived from solver results. It does not independently
invent recommendations or costs.

The response distinguishes bounded candidate-set optimality from global
network optimality. Active constraints are reported only from constraint
details or exact tolerance matching, not from MILP shadow prices.

<a id="docs-sprint3-extended-milp-formulation-md"></a>

### Extended Milp Formulation

### Sprint 3 Extended Deterministic Plan Selection

#### Implemented subproblem

The Phase 5 implementation extends Phase 4's bounded one-cargo selector to
choose among complete, pre-evaluated direct, lighterage and two-leg
transshipment plans. Each plan is a supplied alternative with explicit legs,
physical/tide evaluations, transfer decisions where applicable, a complete
cost breakdown and matching cargo allocation.

For candidate plans `i`:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

`C_i` is the plan's explicit total cost in the request currency. Before model
construction, the selector rejects duplicate IDs, cargo mismatch, incomplete
delivery, plan or cost inconsistency, invalid source status/effective dates,
missing tide decisions, missing transfer information, and any non-feasible
leg or decision. One binary is created for each eligible complete plan and
the single exactly-one constraint selects one plan. Stable lexicographic
candidate-ID tie resolution is applied without perturbing the objective.

The SCIP selector does not create vessel, berth, tide-slot, route, transfer,
booking or cargo-allocation variables. It optimizes over the provided finite
plan list; tide slots and transfer modes are precomputed upstream. It is
therefore a deterministic complete-plan selector, not yet the full C1-C9
multi-cargo stochastic MILP described in
[MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md).

#### Alternative evaluation

- **Direct:** one explicit leg; no transfer service.
- **Lighterage:** one mother-vessel leg plus one explicit lighter cargo leg;
  draft-limited retained quantity and transfer/loss quantities must reconcile.
- **Transshipment:** exactly two connected legs and one explicit hub service;
  cargo quantity must reconcile on both legs and the onward departure must
  follow unloading, transfer, storage and loading.

Required waiting and demurrage costs are separately computed for every
selected tide decision and combined with leg and transfer cost lines. Unknown
rates, contract rules, transfer capacity, or source validity exclude a plan;
they never become zero-cost defaults.

#### Independent verification

`sprint3/optimization/independent_verification/oracle.py::enumerate_transportation_plans` enumerates the
bounded supplied alternatives and independently checks source eligibility,
physical leg limits, tide timing and costs, mass conservation, transfer
capacity and scheduling, then calculates plan costs without calling the
solver's plan-validation helpers or the production cost calculator. The
comparison checks the eligible plan IDs, objective and selected optimal plan.
This only verifies the finite supplied alternatives and does not establish
truth of source data.

#### Not included

Forecast quantiles, congestion scenarios, joint probabilities, booking
timing, multi-cargo assignment, route generation, continuous berth scheduling,
the full Action Plan C1-C9 MILP and B0/B1 comparison are not implemented.
Official S1-S10 cases remain unrun. Test rates, vessel records, tide windows,
routes and transfer services are synthetic and cannot support operational
decisions.

<a id="docs-sprint3-forecast-adapter-model-md"></a>

### Forecast Adapter Model

### Sprint 3 Forecast Adapter Model

`sprint3/optimization/freight_forecasting/forecast_adapter.py` provides `FrozenForecastAdapter`, an adapter
around `FreightForcasting.forecast_inference.ForecastInference`.

#### API

```python
ForecastSource.DATABASE
ForecastSource.CSV

adapter = FrozenForecastAdapter(source=ForecastSource.CSV)
distribution = adapter.predict_distribution(
    route_id,
    vessel_class,
    commodity,
    as_of_date,
    horizon_days,
)
```

The source is explicit. Database mode calls the read-only
`load_freight_observations(require_capesize=True)` path. CSV mode calls the
checksummed research CSV loader. The adapter loads the frozen model once and
reuses it. The implementation explicitly loads
`FreightForcasting.forecast_inference.CAPESIZE_MODEL_PATH`; it never falls back
to the legacy bundle.

The frozen model is SHA-256
`8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`. Its
calibration sidecar is
`8cb7db85b5031db9b6f68398bb19200e501fd4d50c9d597730a0f7e1565e1538`.

The adapter uses `predict_history`, which first builds features only from
observations at or before the requested origin. It checks exact route, vessel
and commodity membership, exact horizon support and target date. It rejects
nonfinite/nonpositive/unordered model output rather than correcting crossing
or positivity defects.

Returned distributions preserve raw Q10/Q50/Q90 and calibrated Q10/Q90 values.
Served uncertainty bounds are calibrated Q10 and calibrated Q90. The model
median `q50_pred` is the Phase 6 deterministic freight rate.

Historical observations are synthetic. An as-of date later than the snapshot
raises `StaleForecastDataError`; an origin without sufficient lag history
raises `InsufficientForecastHistoryError`.

<a id="docs-sprint3-forecast-cost-integration-md"></a>

### Forecast Cost Integration

### Sprint 3 Forecast Cost Integration

Phase 6 uses the frozen model median for deterministic freight:

```text
Q50 freight cost = billable DMT quantity * Q50 USD/DMT
```

For a WMT cargo with explicitly supplied moisture fraction `M`:

```text
DMT = WMT * (1 - M / 100)
```

Missing moisture rejects WMT-to-DMT conversion. Physical intake remains
wet-cargo/maritime-mass logic and must not be substituted for commercial
DMT conversion.

`build_forecast_freight_charge` creates a USD/DMT `CostParameters` charge
with synthetic forecast provenance. `replace_freight_charge_with_forecast`
replaces a direct candidate's freight charge without adding another freight
line. `apply_forecast_freight_to_leg` replaces an individual shipping leg
freight charge. `calculate_forecast_informed_cost_scenarios` preserves
non-freight lines and builds separate Q10/Q50/Q90 total-cost breakdowns.

The selection objective remains:

```text
minimize feasible candidate total_cost using Q50 freight
```

Q50 is the model median forecast, not an expected value and not a probability
weight. Q10 and Q90 costs are illustrative freight-rate scenarios, especially
for multi-leg plans; they are not calibrated joint portfolio intervals.

The full stochastic, congestion, CVaR and booking-time objective remains
unimplemented.

<a id="docs-sprint3-forecast-integration-contract-md"></a>

### Forecast Integration Contract

### Sprint 3 Forecast Integration Contract

#### Purpose and frozen-model boundary

The optimizer consumes forecasts through a small adapter around the existing
`FreightForcasting.forecast_inference.ForecastInference`. The adapter must not
retrain, alter, replace, recalibrate or widen the saved model bundle. Existing
forecast and ingestion behavior remains unchanged.

The source contract is
[`verification_output/sprint2_diagnostic/sprint3_forecast_contract.md`](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md).
The model has 12 trained route/vessel/commodity combinations, supports only
30- and 60-day horizons, returns Q10/Q50/Q90-style forecast values, and uses
`USD/DMT`. The target data is synthetic; BDI/BPI are synthetic proxies.
Forecast labels and source type must travel with every optimizer result.

#### Request contract

The proposed adapter request is a validated object with:

| Field | Type / rule |
|---|---|
| `as_of_date` | ISO-8601 date for the point-in-time feature snapshot. |
| `route_id` | Exact trained route identifier, not a free-form route guess. |
| `vessel_class` | Exact trained categorical level. |
| `commodity` | Exact trained categorical level. |
| `horizon_days` | Integer; exactly 30 or 60. |
| `feature_snapshot` | Feature values derived only from observations available at `as_of_date`, in the model's saved 30-feature order, with saved categorical levels. Never accept target/future leakage. |
| `input_provenance` | Source IDs/references, data classification and snapshot timestamp/hash as available. |

The adapter either returns an envelope described below or a typed rejection.
It must not call `predict()` with manually invented categories, fill missing
features with defaults, or infer unsupported route/vessel/commodity
combinations. An unsupported request includes the exact tuple and reason.
Specifically, no Capesize-to-Haldia forecast may be synthesized.

The currently verified historical inference API may be used for regression
testing. A production/future as-of snapshot builder is a separate input
contract and must provide the same point-in-time guarantee; the optimizer must
not mistake a historical result for a current forecast.

#### Forecast envelope

| Field | Meaning |
|---|---|
| `route_id`, `vessel_class`, `commodity` | Exact trained scenario key. |
| `as_of_date`, `target_date`, `horizon_days` | Forecast origin, target and 30/60-day horizon. Target date must equal origin plus horizon. |
| `q10`, `q50`, `q90` | Positive, ordered calibrated lower, median and upper rates. Names in the existing model result are `q10_cal`, `q50_pred`, and `q90_cal`. |
| `rate_unit` | Literal `USD/DMT`. Never omit or reinterpret as USD/WMT. |
| `target_data_type` | `synthetic`; do not label it observed. |
| `index_data_type` | `synthetic_proxy_not_historical_observation` for the BDI/BPI inputs. |
| `model_bundle_sha256` | SHA-256 of the exact frozen bundle used. |
| `calibration_sha256` | SHA-256 of the matching calibration sidecar when present. |
| `feature_contract_version` | Ordered model feature contract identifier/hash. |
| `input_provenance` | References and cutoff metadata for freight and market features. |

Reject nonfinite, nonpositive or unordered forecast values, invalid dates,
bundle/calibration mismatch, missing provenance, unsupported scenarios or
horizons, and features that fail the existing inference contract. Preserve
the current model's calibration behavior; the adapter must not sort or adjust
values to hide a model/contract defect.

#### Expected-freight semantics

The Action Plan supplies an explicit three-point scenario approximation:
Q10/Q50/Q90 receive weights `0.3/0.4/0.3` (Action Plan §§1.3, 5.1 and 6.6,
pp. 3, 6, 9). The weights sum to `1.0`. This is a plan-defined discrete
approximation, not a probability inferred from the quantile labels and not a
statistically established mean of the predictive distribution. `q50` alone
is never the expected rate.

For a complete freight scenario set, the approximation is:

`weighted_rate = 0.3*q10 + 0.4*q50 + 0.3*q90`

The Action Plan requires crossing these rate cases with port congestion cases,
but does not state whether freight rates and congestion are independent. It
also gives no complete per-port congestion distribution; S5 supplies only a
Paradip `>5 days` condition with weight `0.15`. Do not multiply marginal
weights, fill the remaining congestion probabilities, or report total
expected freight-plus-demurrage cost until a complete joint-probability and
dependence policy is approved. Record the approximation and weights in every
run once that gate is satisfied. Until then, a request requiring the full
expected-cost objective returns `blocked_data`.

The Action Plan dependency inventory predates this checkout's verified
forecast package: the current frozen model supports 12 trained tuples and
30/60-day horizons. Its synthetic Capesize series cover Paradip and
Visakhapatnam; Capesize-Haldia remains unsupported. The Action Plan's older
BCI/BPI-proxy recommendation does not authorize fabrication or extrapolation
of a Capesize-Haldia forecast.

#### Cargo and cost units

Convert chargeable quantity to DMT before multiplying by the forecast rate.
For explicitly measured WMT with known moisture basis and fraction:

`dry_tonnes = wet_tonnes × (1 − moisture_fraction)`

Otherwise reject conversion; no commodity-average moisture default is
permitted. Freight cost then has units:

`USD/DMT × DMT = USD`

Demurrage and other cost terms require approved currency, amount basis,
laytime/rate period and effective date. Normalize them to the same objective
currency and planning period with traceable exchange-rate/source policy if
currency conversion is needed. No tariff or exchange rate is currently
assumed by this contract.

#### Example response shape (illustrative schema only)

The values below are placeholders, not actual forecasts or cost data. They
must not be used as input or acceptance evidence.

```json
{
  "contract_version": "1.0",
  "status": "forecast_ready",
  "scenario": {
    "route_id": "<supported-route-id>",
    "vessel_class": "<supported-vessel-class>",
    "commodity": "<supported-commodity>"
  },
  "as_of_date": "YYYY-MM-DD",
  "target_date": "YYYY-MM-DD",
  "horizon_days": 30,
  "forecast": {
    "q10": null,
    "q50": null,
    "q90": null,
    "rate_unit": "USD/DMT",
    "target_data_type": "synthetic",
    "index_data_type": "synthetic_proxy_not_historical_observation"
  },
  "provenance": {
    "model_bundle_sha256": "<digest>",
    "calibration_sha256": "<digest>",
    "feature_contract_version": "<version-or-digest>",
    "input_snapshot_id": "<snapshot-reference>"
  },
  "expected_cost": {
    "status": "blocked_until_expected_value_method_approved",
    "method_id": null,
    "scenario_weights": null
  },
  "rejections": []
}
```

Null values above are schema placeholders only. A successful response must
contain finite numeric forecasts; an unsupported/blocked response must carry
no fabricated forecast or zero-valued cost.

#### Optimizer-facing result and failure behavior

The optimizer should receive the immutable forecast envelope, then separately
receive normalized cargo, physical constraints, cost schedules and their
provenance. An optimization result must preserve forecast envelope identity
and include:

- `optimal`, `feasible_limit`, `infeasible`, `unsupported`, `blocked_data`,
  `invalid_request` or `solver_unavailable` status;
- selected cargo-to-vessel-class/individual-vessel, port, berth, operating
  window and direct/lighterage/transshipment mode, if a valid solution exists;
- forecast, demurrage, waiting, port/handling and transfer cost breakdown,
  with currency and basis; objective rule/version and solver status/gap;
- excluded alternatives and hard-constraint reason;
- original and converted cargo quantity, moisture basis/conversion, where
  applicable;
- source references, verification/effective dates, data snapshot,
  model/calibration digest, solver version and run identifier.

Do not return a feasible plan if a required physical constraint was skipped
because data was missing. Do not present synthetic forecasts or candidate
routes as actual market conditions or operational permission.

#### Contract tests

1. Frozen-bundle smoke test: valid supported tuple at 30 and 60 days yields
   finite positive values satisfying `q10 <= q50 <= q90` and `USD/DMT`.
2. Unsupported cases: Capesize Haldia, unknown route/vessel/commodity tuple,
   and unsupported horizon are rejected explicitly.
3. Provenance: synthetic classifications, as-of/target dates, feature order,
   model digest and calibration digest are preserved.
4. Point-in-time: altering observations after the as-of date does not alter
   that as-of forecast; target/future features are rejected.
5. Bundle integrity: mismatched calibration and bundle fail rather than
   silently falling back.
6. Units: known WMT/moisture input converts to the independently calculated
   DMT; missing/invalid moisture or basis rejects; USD/DMT is not multiplied
   by WMT.
7. Expected value: verify the Action Plan's exact three-point rate
   approximation against hand calculation; block total expected cost while
   congestion weights or freight/congestion dependence remain unspecified.
8. JSON: deterministic, versioned output includes explicit limitations and
   provenance, with no credential or secret fields.

#### Phase 6 implemented API

The implemented adapter is
`optimization.forecast_adapter.FrozenForecastAdapter`. Source selection is
explicit:

```python
ForecastSource.DATABASE
ForecastSource.CSV
```

Database mode uses a read-only loader with `require_capesize=True`. CSV mode
uses `load_research_observations`, whose repository validation computes/checks
the Capesize and canonical dataset inputs. The adapter loads
`CAPESIZE_MODEL_PATH` once and reuses `ForecastInference.predict_history`.

The typed envelope is `optimization.schemas.ForecastDistribution`. It includes
raw and calibrated quantiles, assessment/target dates, horizon, `USD/DMT`,
model and calibration digests, feature-contract digest, explicit observation
source, synthetic classification, latest observation date and validation
status.

Cost integration functions are in `optimization.cost_calculator`:

- `build_forecast_freight_charge`
- `replace_freight_charge_with_forecast`
- `apply_forecast_freight_to_leg`
- `calculate_forecast_freight_cost`
- `calculate_forecast_informed_cost_scenarios`

An exact forecast-backed candidate is identified by route, vessel and
commodity. Unsupported legs are not assigned a forecast freight line. Mixed
development sources must remain explicitly classified in each cost line.

<a id="docs-sprint3-forecast-support-matrix-md"></a>

### Forecast Support Matrix

### Sprint 3 Frozen Forecast Support Matrix

The support matrix is derived from the verified 21,912-observation research
snapshot and restricted to scenarios recognized by the frozen Capesize
bundle. It contains exactly 12 exact route/vessel/commodity tuples:

| Route | Vessel | Commodity |
|---|---|---|
| AUS-HYD-HLD | Handymax | thermal_coal |
| AUS-HYD-HLD | Supramax | thermal_coal |
| AUS-HYD-PRD | Panamax | coking_coal |
| AUS-HYD-PRD | Panamax | thermal_coal |
| AUS-HYD-PRD | Supramax | thermal_coal |
| AUS-HYD-PRD | Capesize | coking_coal |
| AUS-HYD-PRD | Capesize | thermal_coal |
| AUS-HYD-VIZ | Panamax | coking_coal |
| AUS-HYD-VIZ | Panamax | thermal_coal |
| AUS-HYD-VIZ | Supramax | thermal_coal |
| AUS-HYD-VIZ | Capesize | coking_coal |
| AUS-HYD-VIZ | Capesize | thermal_coal |

Only horizons 30 and 60 are supported. Route identifiers are forecasting
route codes, not database trade-lane IDs, port IDs or berth IDs.

Explicit exclusions:

- Capesize Haldia.
- Dhamra route forecasts.
- Unknown routes and unknown categories.
- Unsupported commodities.
- Unsupported vessel classes.
- Horizons other than 30/60.
- Missing observations or insufficient feature history.
- Substitute predictions based on another route, commodity or vessel class.

The 2025-09-01 origin is supported by the historical snapshot. It is a
retrospective demonstration only, not a current market forecast.

<a id="docs-sprint3-implementation-checklist-md"></a>

### Implementation Checklist

### Sprint 3 Implementation Checklist

The official source documents are readable. The Action Plan is draft v1.0,
dated 27 November 2026, and explicitly says to verify `[Verify]` values before
they are used. Exact source and page references are in
[REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md).

#### Phase 2.5 — Requirements alignment and reference preparation

- [x] Read the 15-page Sprint 3 Action Plan PDF and the EPAM review Markdown.
- [x] Record deliverables, C1-C9, S1-S10, stochastic policy, baselines, gates,
  milestones and mentor recommendations with source references.
- [x] Reconcile the Plan's old Sprint 2 status with current verified evidence;
  document that Capesize-Haldia remains unsupported.
- [x] Audit all seven TOML templates; populate only sourced review/research or
  existing repository values with unit, provenance, verification status and
  explicit assumptions.
- [x] Keep actual dated tide windows, missing vessel properties, Dhamra berth,
  commercial tariffs and unspecified scenario inputs missing.
- [x] Record quantile point weights `0.3/0.4/0.3`, verify they sum to `1.0`,
  and leave congestion weights/dependence blocked.
- [x] Revise provisional migration 004 additively to represent transfer
  services, action-plan vessel fields, tide slots, baselines, output evidence
  and provenance.
- [x] Execute complete Sprint 1 sequence plus revised migration twice on a
  fresh disposable TimescaleDB; do not connect to port 55433.
- [x] Run configuration/SQL regression tests after edits.
- [x] Run `pip check`, the full Sprint 3 pytest suite and the Sprint 2 forecast
  verifier; record actual results in the completion report.
- [x] Confirm verified DB row/scenario counts and Sprint 3 table absence; no
  tracked Sprint 1/2 forecast or notebook files were changed.

#### Phase 3 — Vessel and port constraint modelling

- [x] Add typed cargo, vessel, port, berth, tide, transfer, cost, congestion,
  optimization-input and feasibility-result models with unit/provenance
  validation.
- [x] Implement capacity, loaded-draft, draft-limited-intake, excess-cargo and
  measured-moisture WMT/DMT calculations; preserve fail-closed missing fields.
- [x] Evaluate direct vessel/port/berth/tide candidates for capacity, draft,
  LOA, beam, applicable DWT, commodity, berth type, source eligibility and
  effective dates.
- [x] Add read-only TOML loading and separate development/operational modes;
  operational mode requires verified and effective-dated evidence.
- [x] Add isolated synthetic test fixtures for four vessel classes and
  Haldia, Paradip, Visakhapatnam and Dhamra; all fixture values are test-only.
- [x] Add schema, intake, constraints, loader and candidate-enumeration tests.
- [x] Run full Sprint 3 tests, dependency check, read-only DB validator and
  Sprint 2 forecast verifier; results are in
  [PHASE3_COMPLETION_REPORT.md](#phase3-completion-report).
- [x] Add a synthetic feasibility CLI and Phase 3 model/unit documentation.
- [ ] Keep all S1-S10 solver acceptance cases unrun; do not claim operational
  feasibility or savings.

#### Phase 4 — Deterministic direct-shipping MILP

- [x] Add validated candidate cost inputs and line-level breakdowns with
  explicit currency/rate units, WMT/DMT conversion, missing-vs-zero handling,
  and freight-included bunker/vessel-hire treatment.
- [x] Add a one-cargo direct-plan SCIP model with one binary per eligible
  candidate and exactly-one selection; preserve backend statuses and
  infeasible/insufficient/unsupported candidate diagnostics.
- [x] Re-evaluate candidate physical feasibility and source eligibility before
  solving; prohibit synthetic or research records in operational mode.
- [x] Expose equivalent optima and use a documented stable candidate-ID tie
  rule without perturbing the objective.
- [x] Implement a separate brute-force oracle that independently re-evaluates
  physical limits and direct cost; compare feasible IDs, objective and
  selection.
- [x] Add bounded synthetic tests, including fixed-seed solver/oracle
  comparisons, missing-data and status cases.
- [x] Add JSON CLI demonstration:
  `.venv/bin/python -m sprint3.validation.deterministic_demo`.
- [x] Document the direct cost model, MILP subset and oracle boundary.
- [x] Keep stochastic forecast/congestion costs, booking timing, ETA/laycan,
  tide-slot choice, transfer modes, baselines and official S1-S10 outside
  Phase 4.
- [x] Do not claim operational readiness, savings, or S1-S10 acceptance.

#### Phase 5 — Tide, lighterage and transshipment

- [x] Add timezone-aware evaluation of explicit tide windows, allowable-draft
  semantics, transit fit, waiting, handling and delivery deadline.
- [x] Calculate waiting and demurrage separately using explicit laytime,
  counted time, waiting-count policy, rates, units and provenance; missing
  terms block a complete cost.
- [x] Require a matching tide decision for each tide-restricted leg and
  validate its estimated arrival against the leg's explicit arrival time.
- [x] Evaluate one complete lighterage alternative with draft-limited mother
  intake, explicit onward lighter leg, service capacity/throughput/loss,
  schedule, costs and provenance.
- [x] Evaluate a two-leg, one-hub transshipment alternative; check route,
  quantity, service, transfer duration, storage, onward departure timing,
  costs and provenance.
- [x] Extend deterministic SCIP selection to complete direct, lighterage and
  transshipment plans without replacing the Phase 4 direct interface.
- [x] Extend the independent exhaustive oracle to recalculate tide schedule,
  transfer timing, physical feasibility, cargo conservation and costs.
- [x] Add synthetic fixtures, focused tests and JSON demonstration; keep
  synthetic inputs isolated and label them as development evidence.
- [x] Run all Sprint 3 tests, dependency check, Sprint 2 forecast verifier,
  direct demo and transfer demo; record actual results in
  [PHASE5_COMPLETION_REPORT.md](#phase5-completion-report).
- [x] Keep forecast/stochastic integration, booking timing, route ETA/laycan,
  baseline comparison and S1-S10 acceptance outside Phase 5.
- [x] Do not claim operational readiness or commercial savings.

#### Phase 6 — Frozen forecast integration

- [x] Reuse `ForecastInference` and explicitly load
  `quantile_models_capesize.joblib`; do not load or retrain a replacement.
- [x] Support explicit read-only database and checksummed-CSV observation
  sources; preserve source selection in forecast provenance.
- [x] Add typed `ForecastDistribution` and exact 12-tuple support matrix.
- [x] Enforce horizons 30/60, point-in-time `predict_history`, target dates,
  positive ordered calibrated quantiles and stale/missing-history statuses.
- [x] Reject Capesize-Haldia, Dhamra, unknown tuple, unsupported commodity,
  unsupported vessel and unsupported horizon requests.
- [x] Use Q50 as the deterministic USD/DMT freight rate and require explicit
  moisture for WMT-to-DMT conversion.
- [x] Preserve non-freight costs and expose Q10/Q50/Q90 illustrative totals.
- [x] Expose forecast-backed shipping-leg and direct-candidate cost helpers.
- [x] Add independent forecast cost arithmetic verification.
- [x] Add forecast adapter, contract, cost and informed-solver tests.
- [x] Add synthetic historical JSON forecast optimization demonstration.
- [ ] Run the final complete suite, forecast verifier and all demonstration
  commands; mark report evidence only after execution.
- [ ] Keep weighted stochastic optimization and booking choice outside scope.
- [ ] Do not mark S1-S10 passed or claim operational readiness.

#### Gate 0 — Approved requirements and scope

- [x] Source documents are present and readable.
- [ ] Obtain confirmation that draft Action Plan v1.0 is the approved baseline.
- [ ] Resolve the Plan's migration-name mismatch (`005_sprint3_schema.sql`)
  against the repository's existing migration sequence through 003.
- [ ] Confirm the stale Plan statements about missing Sprint 2 inference,
  eight scenarios and units against the current frozen model and contract.
- [ ] Confirm the stated no-Capesize-Haldia constraint and any explicit
  Capesize proxy policy without changing the frozen model.
- [ ] Keep Sprint 1/2 notebooks, assertions, ingestion and forecast behavior
  untouched.

#### Gate 1 — Source data readiness (blocking for operational decisions)

- [ ] Primary-source, current vessel particulars: usable capacity, DWT,
  light/laden draft or hydrostatics/TPC, LOA, beam, speed and fuel use.
- [ ] Current/effective port and berth allowable draft, beam, LOA, channel/UKC,
  availability and commodity/berth compatibility for selected scenarios.
- [ ] Add sourced Dhamra identity/berth data only after approval; source
  Sandheads transfer location, lighter capacity, weather limits and tariff.
- [ ] Obtain at least six effective-dated Haldia/Sandheads spring/neap tide
  slots with current allowable drafts and source references.
- [ ] Replace or clearly retain warnings for proxy sailing distances on
  scenario lanes.
- [ ] Obtain port-specific handling, laytime, demurrage, waiting, bunker,
  lighterage and transshipment rates/terms, currency and units.
- [ ] Establish measured cargo moisture and basis for WMT-to-DMT conversion.
- [ ] Complete congestion distributions with probabilities summing to one;
  approve freight/congestion dependence policy.
- [ ] Resolve missing S1-S10 quantity, unit, route, candidate and time inputs
  from an approved source; do not invent them.

#### Gate 2 — Input and forecast contracts

- [x] Add source-aware, read-only TOML loader for vessel/port/tide references;
  no writes to the verified database.
- [ ] Add a DB-backed as-of snapshot loader after database migration approval.
- [ ] Reject partially verified, expired, missing or conflicting hard
  physical constraints for operational feasibility.
- [ ] Implement frozen forecast adapter for exact 12 supported tuples and only
  30/60-day horizons; retain `USD/DMT` and synthetic provenance.
- [ ] Explicitly reject Capesize-Haldia and every untrained tuple.
- [ ] Supply an approved current rate for `book now`; current rate is not
  implied by a future-horizon quantile.
- [ ] Preserve model/calibration/feature digests, cutoff, target date and
  input provenance; do not retrain/recalibrate the frozen bundle.
- [ ] Implement approved scenario policy; require complete joint weights and
  label three-point expected cost as an approximation.

#### Gate 3 — Vessel, port, tide and transfer constraint model

- [ ] Peer-review MILP notation and C1-C9 before model implementation.
- [ ] Implement vessel intake from verified hydrostatics/TPC or an explicitly
  approved, bounded approximation.
- [ ] Enforce capacity, draft, LOA, beam, berth type/commodity, tide slot,
  waiting, laycan, transfer capacity/throughput/loss and source freshness.
- [ ] Include direct, Sandheads lighterage and Dhamra transshipment only when
  their services are source-backed.
- [ ] Return explicit blocked/infeasible reason; never relax missing limits.
- [ ] Keep all draft, tide and cost parameters source-tagged and effective-dated.

#### Gate 4 — Full stochastic MILP, oracle and baselines

- [x] Add the bounded deterministic direct-shipping SCIP subset with explicit
  statuses and objective decomposition (Phase 4).
- [ ] Extend the model to the complete multi-parcel stochastic objective and
  all C1-C9 constraints.
- [ ] Include freight, lighterage/bunkering, voyage, port/handling, waiting
  and scenario-weighted demurrage on compatible units/currency.
- [x] Implement independent brute-force comparison for bounded deterministic
  direct plans.
- [x] Extend the independent oracle and returned-plan checker to deterministic
  transfer and tide decisions (Phase 5).
- [ ] Extend independent checking to stochastic, booking and laycan decisions.
- [ ] Add property tests: more allowable draft never increases lighterage;
  higher demurrage never lowers total cost.
- [ ] Implement exact S1-S10 cases once required inputs are approved; compare
  each bounded case with the oracle.
- [ ] Freeze B0/B1 definitions before reviewing results (Plan Day 10).
- [ ] Compare same inputs and synthetic as-of dates; report mean/median cost
  per tonne, total cost, demurrage, share cheaper and spread.
- [ ] Label all savings/replay output `indicative - synthetic freight data`;
  make no 10-15% savings claim unless results support it.
- [ ] Meet `<10 s` scenario solve goal and document hardware/version.

#### Gate 5 — Explainability and handover

- [ ] Version and validate JSON request/response contract.
- [ ] Include selected plan, cost breakdown, quantiles, source tags, units,
  assumptions, binding constraints, excluded candidates and runner-up cost gap.
- [ ] Include model, calibration, solver, Git and input-snapshot provenance.
- [ ] Add one-command clean rebuild, solver logs, test evidence and acceptance
  report.
- [ ] Preserve limitations: synthetic rates, proxy distances, simplified
  intake, sparse scenarios, 30/60 horizons and no real-market validation.
- [ ] Handover stable interface to Sprint 4; do not implement dashboard here.

#### Ten Action Plan acceptance cases

| ID | Source-defined behavior | Input completeness | Solver/oracle status |
|---|---|---|---|
| S1 | Compare 7.8 m neap-tide lighterage vs spring-tide wait; never direct full-laden Panamax. | Missing quantity, vessel hydrostatics, tide schedule, transfer/cost/laycan. | Not run |
| S2 | Reject direct Capesize-Haldia; choose supported transshipment/deep-water plan or cheaper smaller class. | Missing quantity, route, Dhamra berth/service/cost and forecast mapping. | Not run |
| S3 | Coking coal only to compatible Paradip berth; distinguish demurrage. | Missing berth permissions, tariff/laytime and cargo/vessel details. | Not run |
| S4 | Exclude Visakhapatnam vessel over LOA/beam limit. | Missing vessel and selected berth limits. | Not run |
| S5 | Paradip >5-day congestion at 15%; price expected demurrage. | Remaining congestion distribution, dependence, tariff and alternatives missing. | Not run |
| S6 | Compare Q90 +30-day spike and falling Q50; calculate rate-fall probability/saving respecting laycan. | Route, current rate, laycan and joint scenario data missing. | Not run |
| S7 | Tight laycan makes wait infeasible; book now and flag forgone savings. | Actual laycan, ETA, route and current rate missing. | Not run |
| S8 | About 40,000 tonnes; smaller Supramax/Handymax expected to beat larger classes. | Commodity, route, WMT/DMT, vessel capacities and cost schedules missing. | Not run |
| S9 | Three-day Bay of Bengal closure; recompute plan and cost increase. | Exact port, probability, candidates and tariffs missing. | Not run |
| S10 | No vessel meets draft, LOA and laycan; return diagnostics, not crash/violation. | Numeric fixture absent. | Not run |

#### Phase boundaries and current stop condition

Phases 1-5 are complete within their stated boundaries. The full stochastic
optimizer and all official S1-S10 cases remain incomplete. Phases 4-5 provide
synthetic deterministic complete-plan selection only; operational decisions
remain blocked by Gate 0 approval and Gate 1 source data.

#### Phase 7 checklist

- [x] Typed stochastic, congestion, joint, booking and risk records
- [x] Three-point freight and congestion probability validation
- [x] Scenario-specific demurrage and weighted expected cost
- [x] Bounded SCIP complete-plan stochastic selector
- [x] Independent stochastic oracle
- [x] Synthetic end-to-end stochastic demo
- [ ] Approved operational joint/dependence and congestion distributions
- [ ] Current spot rates, laycan and effective port tariffs
- [ ] Official S1-S10 acceptance execution

#### Phase 7.5 audit

- [x] Trace 24 stochastic test conditions
- [x] Correct forged-cost and positive-probability infeasibility gaps
- [x] Add booking schedule propagation and horizon validation
- [x] Validate supplied joint marginal probabilities
- [x] Add stochastic oracle component/expected-cost validation
- [x] Verify frozen model and calibration checksum linkage
- [ ] Execute official S1-S10 acceptance fixtures

#### Phase 8 synthetic acceptance

- [x] Freeze isolated S1-S10 synthetic fixture catalog
- [x] Generate JSON/CSV/Markdown acceptance reports
- [x] Execute 9 representable synthetic scenarios
- [x] Preserve S2 as BLOCKED
- [x] Verify community CSV 771 rows / 257 per index
- [ ] Load community rows into verified DB, awaiting explicit approval
- [ ] Execute official operational S1-S10 acceptance

#### Phase 9

- [x] B0/B1 typed baseline modules
- [x] Synthetic baseline comparison demo
- [x] Offline synthetic replay interface
- [x] Synthetic sensitivity interface
- [x] Baseline, replay, sensitivity and oracle tests
- [ ] Verified database replay
- [ ] Community market-index database ingestion
- [ ] Formal operational savings evidence

#### Phase 10

- [x] Recommendation and explainability records
- [x] Solver-derived deterministic recommendation demo
- [x] Cost, constraint, runner-up and rejection explanations
- [x] Versioned JSON response contract
- [x] JSON Schema request/response/error examples
- [x] Phase 9 evidence reconciliation
- [ ] Forecast/risk fields for stochastic explainable demo
- [ ] Formal operational API readiness

#### Sprint 3 closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](#cleanup-and-integrity) record
current statuses. Published [transfer charge components](#docs-sprint3-lighterage-model-md)
and [Dhamra design references](#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

<a id="docs-sprint3-independent-oracle-md"></a>

### Independent Oracle

### Sprint 3 Independent Deterministic Oracles

#### Purpose and independence boundary

[`sprint3/optimization/independent_verification/oracle.py`](../optimization/independent_verification/oracle.py) exhaustively checks
small direct-shipping instances and bounded complete transportation-plan
instances against SCIP. The direct oracle does not call
`optimization.constraints`, `optimization.cost_calculator`, solver candidate
preparation, or MILP objective/constraint helpers. It directly re-evaluates
source eligibility/effective dates, required physical fields, cargo unit
conversion, capacity, draft intake, berth LOA/beam/commodity/class/type, and
each cost line.

It shares typed input records so both implementations consume the same
declared request and evidence. This shared data contract is the only intended
common model layer; computations are independently implemented.

The transportation oracle independently re-evaluates source eligibility,
physical limits at every leg endpoint, tide-window schedule and waiting cost,
cargo mass conservation, transfer service eligibility/capacity/throughput,
transfer duration, onward departure timing, and complete-plan cost. It does
not call the production constraint evaluator, cost calculator, tide
evaluator, transfer evaluator, or solver plan-validation helpers. A required
tide decision must match the explicit leg arrival timestamp.

#### Oracle results

`enumerate_direct_plans()` returns per-candidate:

- independent physical feasibility classification and reasons;
- line-by-line charge quantity, rate, unit and amount;
- candidate objective, if complete;
- complete feasible candidate IDs, global objective and all equivalent
  optimum IDs.

`verify_milp_result()` compares the exact feasible candidate set, optimal
status/objective, and selected candidate membership in the oracle's optimum
set. A mismatch produces structured diagnostics and `verified = false`; the
demo raises an explicit failure instead of printing success.

`enumerate_transportation_plans()` returns independent per-plan status,
reasons, line costs, feasible IDs, global objective and equivalent optimum
IDs. `verify_transportation_result()` compares eligible IDs, status,
objective and selection with the SCIP result.

#### Numerical policy

Objective and tie comparisons use explicit relative and absolute tolerances
(default `1e-9` and `1e-7`). The oracle enumerates the bounded candidate list;
it is not intended for large production spaces. It treats an incomplete cost
or unsupported physical record as blocked, never as a zero-cost candidate.

#### Test evidence and limitations

Tests compare SCIP with the oracles on hand-authored synthetic choices and
fixed-seed bounded candidate sets, include physically infeasible candidates,
verify ties and forged cost/feasibility detection, and cover tide and transfer
schedule constraints. These tests are regression evidence for the supplied
candidate-selection subproblems only.

The oracle cannot verify source truth, frozen-model forecasts, route-derived
ETA, tide predictions, weather/navigation, SQL persistence, stochastic
scenario weights, baselines, or official S1-S10 cases. It verifies internal
consistency and independently recomputes results from provided input records;
synthetic fixtures cannot establish operational validity.

<a id="docs-sprint3-joint-scenario-generation-md"></a>

### Joint Scenario Generation

### Joint Scenario Generation

Freight is approximated by calibrated Q10, Q50 and Q90 with weights 0.30,
0.40 and 0.30. These are an explicit three-point approximation, not a
statistical mean of the LightGBM distribution.

Where independence is explicitly configured, joint weights are the Cartesian
product of freight and congestion probabilities. Supplied joint distributions
are accepted only under `supplied_joint` provenance. Operational mode does not
assume independence.

<a id="docs-sprint3-lighterage-model-md"></a>

### Lighterage Model

### Sprint 3 Lighterage Model

#### Scope

`sprint3/optimization/transportation_alternatives/transfer_optimizer.py::evaluate_lighterage` evaluates one
complete, pre-specified mother-vessel plus lighter-vessel alternative. It
does not discover services, schedule a fleet, split the operation into
multiple lighter voyages, or choose lighterage instead of direct shipping.
The deterministic plan selector compares only complete alternatives supplied
by its caller.

#### Intake and cargo conservation

Convert requested cargo to WMT only when the declared basis and moisture
permit it. At the most restrictive sourced draft limit `D_allowed`, compute
the mother vessel's intake using the existing bounded linear draft
approximation:

```text
Q_retained = min(Q_requested_WMT, Qmax * (D_allowed - D_light) /
                                  (D_laden - D_light))
Q_lightered = Q_requested_WMT - Q_retained
Q_loss = Q_lightered * loss_percent / 100
Q_onward = Q_lightered - Q_loss
```

The mother-vessel leg quantity must equal `Q_retained`; the onward leg
quantity must equal `Q_onward`. A no-excess case is not represented as a
lighterage plan. If transfer loss leaves the requested cargo short, the
alternative is infeasible rather than silently treated as full delivery.
Usable capacity is not inferred from DWT.

#### Service, legs and cost

A service must be explicitly identified as lighterage, match the declared
route, be available and effective on the evaluation date, allow the
commodity, and provide capacity, throughput, loss, delay and cost parameters.
Capacity shortfall is unsupported by this single-operation implementation;
it does not implicitly model repeated barge trips. Each leg is checked for
physical feasibility and any required tide decision. Required waiting costs
are included once per matched vessel/port/slot. Service cost must include an
appropriate transfer/handling/lighterage charge; positive duration requires a
rate, and missing rates are not converted to zero.

The transfer duration is:

```text
duration_hours = service_delay_hours
               + transferred_WMT / throughput_WMT_per_day * 24
```

The recorded result keeps retained, transferred, delivered and lost WMT,
post-draft estimate, duration, leg identities, cost lines and source
provenance.

#### Limitations

This evaluates an explicit candidate, not operational dispatch. It does not
model barge capacity across multiple trips, fleet assignment, weather limits,
anchorage queues, loading sequence or transfer overlap. Current service
fixtures, port limits, costs and timestamps are synthetic development inputs.
No actual Sandheads service, capacity, tariff or schedule is available; no
production lighterage recommendation is supported.

Tests cover draft-limited intake, complete route/leg requirements, capacity
shortage, service availability/commodity, explicit loss, missing throughput
and costs, tide matching and oracle comparison. Official S1-S10 acceptance
remains unrun.

<a id="docs-sprint3-market-replay-methodology-md"></a>

### Market Replay Methodology

### Market replay methodology

This bounded development run uses the frozen Sprint 2 forecast bundle and
checksummed synthetic freight history for Panamax coking coal on AUS-HYD-PRD.
The live database parity gate is run separately. The replay builds information
at each 2025 origin, reads the exact-date spot, runs B0/B1, constructs weighted
30/60-day booking alternatives and optimizes with SCIP. The independent oracle
checks the selected booking decision. Only after selection does replay retrieve
the price at the selected offset. The three decisions use the same cargo and
normal-case non-freight cost for retrospective evaluation.

The [training manifest](../../FreightForcasting/data/processed/capesize_evaluation/training_manifest.json)
records 2021–2023 training, January–June 2024 iteration selection, July–December
2024 calibration, and calendar 2025 testing. These are post-fit test-period origins,
but 2025 was previously inspected; this is not a new untouched holdout. The data
and non-freight terms are synthetic: no realized contract, operational delay,
route-wide or commercial savings claim is supported.

See the [replay evidence](#cleanup-and-integrity) and
[comparisons](#final-baseline-verification-archive).

<a id="docs-sprint3-mathematical-formulation-md"></a>

### Mathematical Formulation

### Sprint 3 Mathematical Formulation

#### Status and source

This is the requirements-aligned full Sprint 3 MILP specification and records
the bounded deterministic direct-shipping subset implemented in Phase 4. It
follows [FreightIQ_Sprint3_Action_Plan.pdf](../docs/references/FreightIQ_Sprint3_Action_Plan.pdf),
§§1.2-1.3 and 6.4-6.6 (pp. 2-3, 8-9), plus the MILP and physical-constraint
recommendation in [02_Team_Binary_FreightIQ_Review.md](../docs/references/02_Team_Binary_FreightIQ_Review.md),
§3B.

The Action Plan labels vessel, port and intake values `[Verify]`. Inputs below
must be source-backed and effective for the planned date. No result can be
computed from this document alone.

#### Sets and indices

- `c in C`: cargo parcels.
- `v in V`: candidate vessels or class-level options with sourced particulars.
- `p in P`: discharge ports (Paradip, Haldia, Visakhapatnam, Dhamra).
- `b in B(p)`: eligible berths at port `p`.
- `m in M`: direct, lighterage or transshipment.
- `tau in T(p)`: dated tide/operating slots.
- `s in S`: joint freight/congestion scenarios with weights `pi_s`.
- `beta in {0, 30, 60}`: booking now, +30 days or +60 days.

Candidate combinations should be filtered only after explicit sourced
compatibility checks. A missing physical value must block that candidate; it
must not silently disappear as an unconstrained feasible option.

#### Parameters

For cargo parcel `c`:

- `Q_c`: requested quantity, in declared `WMT` or `DMT`.
- `[L_c, U_c]`: laycan interval.
- commodity, required berth/handling type, moisture fraction and basis, and
  split/unserved policy.

For vessel `v`:

- `Qmax_v`: usable cargo capacity in tonnes (not DWT alone).
- `Dlight_v`, `Dladen_v`: light and laden draft in metres.
- `LOA_v`, `Beam_v`: length overall and beam in metres.
- optional hydrostatics/TPC curve, speed in knots, fuel use in tonnes/day and
  daily cost with currency/unit.

For port/berth `p,b` and slot `tau`:

- `Dmax_p,tau`: current allowable draft, including the applicable tide,
  channel and under-keel-clearance conditions.
- `LOAmax_b`, `Beammax_b`, berth type, commodity permission and availability.
- `LT_p,b`: allowed laytime.
- `DR_p,b`: demurrage tariff in a declared currency/day basis.
- sourced transfer capacity, throughput, loss, delay and lighterage /
  transshipment costs where the selected mode requires transfer.

For scenario `s` and booking choice `beta`:

- `R_v,s,beta`: freight rate in `USD/DMT`.
- `W_p,s`: congestion wait in days.
- `pi_s`: probability weight for the complete joint scenario.
- other sourced voyage, bunker, port, handling and waiting costs in normalized
  currency and unit basis.

#### Unit normalization

Forecast cost is charged against dry tonnes:

`freight_cost = R_v,s,beta [USD/DMT] * Q_c [DMT]`

Only if a measured moisture fraction `M_c` and its basis are available may a
wet quantity be converted:

`Q_c^DMT = Q_c^WMT * (1 - M_c)`

Reject WMT-to-DMT conversion when moisture or basis is absent, invalid, or
inconsistent. Never multiply `USD/DMT` by WMT. Preserve original and
normalized values, units, moisture details, source and rule in the run
explanation.

#### Vessel intake approximation

The Action Plan proposes the following linear draft approximation (§6.4,
p. 8):

`I_v(D) = clip(Qmax_v * (D - Dlight_v) / (Dladen_v - Dlight_v), 0, Qmax_v)`

Here the numerator/denominator use metres and `I_v` returns tonnes. This is a
simplification; real vessels need sourced hydrostatics/TPC data. The example
must stay behind one domain interface so it can be replaced. `Dmax` is a
parameter for each candidate berth/slot, so the resulting intake bound can be
precomputed per option. Do not extrapolate beyond light/laden draft or
silently assume a vessel capacity.

#### Decision variables

- `x_c,v,p,b,m,beta in {0,1}`: choose the assignment/mode/booking option.
- `y_c,tau in {0,1}`: select a tide/time slot.
- `ell_c >= 0`: tonnes lightered or transshipped.
- `e_c,s >= 0`: excess laytime days in scenario `s`.
- `u_c >= 0` (or approved binary/slack): explicitly unserved quantity when
  the request policy permits reporting infeasibility.

The Action Plan's C1 says each parcel is assigned once and unserved slack is
explicit; a business rule must decide whether any partial/unserved quantity
is permissible. It must not be used to conceal unmet demand.

Link binary choices to quantities with bounds derived from request quantity
and verified capacity. Avoid arbitrary large big-M constants; document any
linearization and its valid finite bound.

#### Objective

For a complete, explicitly weighted joint scenario set, minimize:

```text
sum_s pi_s * [
    sum_(c,v,p,b,m,beta) R_v,s,beta * Q_c^DMT * x_c,v,p,b,m,beta
  + expected demurrage: DR_p,b * e_c,s
]
+ lighterage / transshipment charges
+ voyage and bunker costs
+ port dues and handling charges
+ sourced waiting / vessel daily costs
```

The Plan's top-level objective is ocean freight + lighterage/bunkering +
`E[Demurrage]` (§1.2, p. 2); §6.4 (p. 8) additionally lists voyage/bunker,
port dues and waiting cost. Currency, charge basis, effective date and
normalization must be explicit. The objective must not contain assumed
commercial values as if they were verified.

#### Constraints

The following IDs trace to Action Plan §6.4 (pp. 8-9):

**C1 — Assignment / explicit unserved demand**

Every parcel is assigned exactly once to a vessel, port, berth, mode and
booking time, or represented by explicit unserved slack according to the
approved request policy. No parcel silently disappears.

**C2 — Direct-mode draft and cargo intake**

For a selected direct call at `(p,b,tau)`:

`Q_c^DMT <= I_v(Dmax_p,tau)`

The relevant vessel arrival draft must be calculated from actual loading
condition / hydrostatics or the approved intake approximation.

**C3 — Transfer shortfall and capacity**

For a lighterage/transshipment option:

`ell_c >= Q_c^DMT - I_v(Dmax_p,tau)`

`ell_c <= transfer_capacity`

Enforce transfer throughput, transfer loss, time, location and vessel/barge
compatibility where supplied. A transfer mode without a sourced service and
cost is not a feasible alternative.

**C4 — LOA and beam**

For every selected vessel/berth:

`LOA_v <= LOAmax_b`

`Beam_v <= Beammax_b`

Remove impossible combinations before solve and retain auditable exclusion
reasons. The independent result checker must re-evaluate these limits.

**C5 — Tide-slot selection and waiting**

Select exactly one valid slot where a port is tide-restricted. The slot
determines allowable draft and waiting `w_tau`. Require a current slot with
known date/time, tide type, datum, source and verification state.

**C6 — Laycan**

Compute `ETA` from the sourced sailing distance and vessel speed, then require:

`L_c <= ETA + w_tau <= U_c`

The Action Plan specifically warns that existing lane distances are proxies
(§3.1, p. 4); a proxy must remain labelled and cannot be passed off as an
observed navigation distance.

**C7 — Expected demurrage**

For each complete scenario:

`e_c,s >= W_p,s + w_tau + discharge_days_c,p,b - LT_p,b`

`e_c,s >= 0`

When the objective minimizes nonnegative demurrage cost, this excess equals
the positive laytime overrun. Require sourced wait, discharge rate, laytime,
demurrage amount and currency/unit.

**C8 — Berth/commodity compatibility**

Only assign a commodity to a berth whose sourced terminal/berth permission
matches. For example, the S3 coking-coal test must distinguish compatible
mechanized/manual berth records as the case specifies.

**C9 — Transshipment routing**

Transshipment is through a sourced deep-water port (Dhamra is the Plan's
example), with the additional coastal/barge leg, cost, delay, capacity and
loss represented. Missing Dhamra berth/service data blocks this alternative;
do not manufacture a Dhamra record.

#### Stochastic approximation and booking choice

The Action Plan assigns Q10/Q50/Q90 scenario weights `0.3/0.4/0.3`
(§§1.3, 5.1, 6.6, pp. 3, 6, 9); the sum is `1.0`. This is a discrete
three-point approximation. It does not imply the exact forecast has a
statistically established mean, nor that a value labelled Q10/Q50/Q90 has
those scenario probabilities by itself.

Crossing these rate scenarios with normal/moderate/severe congestion scenarios
requires a complete port-specific congestion distribution and joint weights.
The source does not specify whether freight and congestion are independent.
Do not calculate a product distribution or expected cost until that dependence
policy is approved. S5 supplies only one Paradip condition (>5 days at 15%);
it is not a complete distribution.

For `beta=30` or `60`, use only an exact supported route/vessel/commodity
forecast at that horizon. For `beta=0`, use an approved current booking rate.
The Plan's `P(rate falls)` is calculated from the approved discrete forecast
scenarios relative to that current rate, not inferred from quantile labels.
No Capesize-Haldia forecast is supported by the frozen model; do not generate
one or map another route to Haldia without an approved explicit rule.

#### Independent oracle and acceptance

The brute-force oracle must independently enumerate every feasible option
for bounded scenarios, independently recompute cost, and compare the selected
MILP objective and assignment. It must not call MILP constraint or objective
helpers. Independently validate every returned physical constraint.

Source scenarios S1-S10 and their missing fields are listed in
[REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md) and
`sprint3/config/acceptance_scenarios.toml`. Official S1-S10 inputs remain
incomplete and no scenario is marked passed by the Phase 4 synthetic tests.

#### Phase 4 implemented deterministic direct subset

The current solver handles one cargo request and a finite list of direct
vessel/port/berth/tide candidate plans. It rechecks Phase 3 physical
feasibility and computes each plan's explicit direct cost before building:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

There is one binary per physically feasible candidate with a complete
candidate-specific cost breakdown. A missing cost schedule is never assigned
zero. SCIP status, objective/bound/gap, exact candidate counts, rejection
reasons, line costs, source provenance and numerical ties are returned
explicitly. Equivalent optima are resolved by lexicographically smallest
candidate ID; no artificial perturbation is added to the objective. Bounded
instances are checked by a separate exhaustive oracle that independently
re-evaluates physical feasibility and direct cost.

This subset uses direct deterministic rates only. It does not implement the
full scenario-weighted objective above: Q10/Q50/Q90, congestion, joint
probabilities, booking timing, laycan/ETA, tide-slot optimization, lighterage,
transshipment, B0/B1 comparison and S1-S10 acceptance remain unimplemented or
unrun. Synthetic test rates cannot support operational decisions.

#### Phase 5 implemented complete-plan selector

Phase 5 extends the deterministic selector to a finite set of fully described
direct, lighterage and two-leg transshipment plans. Each plan is evaluated
before the solver call, including physical feasibility, any required tide
slot, transfer service, cargo conservation and complete scoped costs. The
selector uses one binary per eligible plan and exactly one selected plan:

```text
x_i in {0, 1}
minimize  sum_i C_i * x_i
subject to sum_i x_i = 1
```

Tide timing uses the supplied estimated arrival `A`, slot `[S,E]`, transit
duration `T`, handling duration `H`, and deadline `D`:

```text
entry       = max(A, S)
transit_end = entry + T
delivery    = transit_end + H
waiting     = max(0, entry - A)
```

The candidate is time-feasible only if arrival belongs to its requested
arrival window, arrival is no later than slot close, transit ends within the
slot, and delivery meets the deadline. Waiting cost is `waiting_hours / 24`
times an explicit currency/day waiting rate. Demurrage is independently
calculated from explicit laytime, prior counted hours and whether waiting
counts toward laytime. Missing contractual inputs or required rates block
the cost.

Lighterage evaluates one mother-vessel intake at the most restrictive
source-backed draft, then requires explicit retained and lightered cargo
legs. Transshipment is limited to two connected legs through one declared
hub. Its onward departure must follow first-leg arrival, unloading, service
transfer duration, storage and second-leg loading. Both alternatives require
source-qualified service capacity, throughput, availability, commodity
permission, transfer loss and complete costs. Multiple lighterage voyages,
lossy delivery of the full request, and implicit route splitting are not
accepted.

The independent transportation oracle enumerates the bounded complete-plan
list and recalculates physical feasibility, tide schedule, transfer timing,
cargo conservation and cost lines. SCIP/oracle agreement verifies only those
supplied plans; it does not prove source truth or operational suitability.

This remains a complete-plan selector, not the full multi-cargo C1-C9 MILP.
It does not generate routes, slots or transfer choices; integrate forecasts,
congestion or joint probabilities; optimize booking time or laycan; or run
B0/B1 baselines. All Phase 5 fixture values are synthetic, and S1-S10 remain
unrun.

#### Phase 6 frozen-forecast deterministic objective

Phase 6 consumes the existing frozen Capesize-inclusive point-in-time forecast
distribution only for eligible exact route/vessel/commodity tuples. The
selected deterministic freight rate is calibrated? The median is
`q50_pred = q50`; Q10 and Q90 used in reporting are calibrated:

```text
R_v,c = Q50 USD/DMT
F_v,c = Q50 * DMT_c
```

For WMT cargo:

```text
DMT_c = WMT_c * (1 - M_c / 100)
```

The moisture fraction is mandatory for conversion. The direct objective uses
the resulting Q50 freight charge plus the candidate's unchanged port,
handling, waiting, demurrage and other explicit direct costs:

```text
min sum_i C_i^Q50 x_i
subject to sum_i x_i = 1
```

For transportation plans, every shipping leg with a supported exact forecast
can receive its own Q50 freight charge. Unsupported legs require a separate
provenance-labelled rate or exclude the candidate. No forecast is fabricated
for a Panamax, Capesize, commodity or route that is absent from the 12-tuple
support matrix.

Q10/Q50/Q90 cost breakdowns are retained as illustrative freight-rate
scenarios. They are not statistically calibrated portfolio intervals and must
not be combined with a congestion distribution until a complete joint policy
is approved. Q50 is the frozen model median, not an expected value.

#### Phase 7 implementation boundary

The implementation evaluates supplied complete plans with one binary variable
per plan and minimizes the weighted sum of scenario total costs. It returns
expected, extremal and variance-style risk metrics from the actual discrete
distribution. Freight/congestion independence is explicit and operational
mode does not invent a dependence policy. Congestion values remain incomplete
unless explicitly supplied in synthetic development fixtures.

#### Phase 7.5 correctness boundary

Expected cost is accepted only when it equals the independent weighted sum of
scenario component totals. Any positive-probability infeasible scenario excludes
the candidate. Booking offset is a first-stage schedule transformation, not a
label on an unchanged ETA. The implementation remains a bounded complete-plan
selector and not a global multi-cargo recourse MILP.

<a id="docs-sprint3-operational-data-verification-register-md"></a>

### Operational Data Verification Register

### Operational Data Verification Register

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

#### Verified database index-ingestion command

Do not execute without explicit approval:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 \
  -c "\copy stage_indices (observation_date,index_code,value,unit,source,source_url,source_type,verification_status,aggregation_method) FROM '/tmp/weekly_indices_2021_2025.csv' WITH (FORMAT csv, HEADER true)" \
  -f "Data Collection/08_Code_and_Handover/scripts/ingest_weekly_indices.sql"
```

The source row and staging table must match the repository SQL. The command
uses no delete/reset and ON CONFLICT is used by the ingestion script.

#### Sprint 3 closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](#cleanup-and-integrity) record
current statuses. Published [transfer charge components](#docs-sprint3-lighterage-model-md)
and [Dhamra design references](#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

<a id="docs-sprint3-phase7-test-traceability-md"></a>

### Phase7 Test Traceability

### Phase 7 Test Traceability

The 24 requested conditions map to the following implementation and test evidence.

| # | Condition | Existing/current test evidence | Status |
|---|---|---|---|
| 1 | Three-point weights | `test_scenario_generator.py::test_three_point_weights_expected_value_and_order` | PASS |
| 2 | Joint probabilities | `test_scenario_generator.py::test_invalid_and_zero_probability_joint_sets`; `test_supplied_joint_marginals_must_match` | PASS |
| 3 | Invalid weights | scenario-generator tests; congestion/weight validation | PASS |
| 4 | Zero-probability scenarios | configuration and joint weight validation; solver ignores zero-probability infeasibility | PASS |
| 5 | Missing congestion | `test_congestion_model.py`; `test_config.py::test_single_congestion_stress_input...` | PASS |
| 6 | Scenario demurrage | `test_stochastic_costs.py::test_demurrage_scenario_is_calculated_at_scenario_time` | PASS |
| 7 | Zero demurrage | same demurrage test at counted 8 / laytime 10 | PASS |
| 8 | Positive demurrage | same demurrage test at counted 12 / laytime 10 | PASS |
| 9 | Q50 differs from expected optimum | `test_stochastic_solver.py::test_q50_candidate_differs_from_expected_cost_optimum` | PASS |
| 10 | Booking now optimum | deterministic booking/data model; stochastic now requires explicit spot rate | PARTIAL |
| 11 | 30-day optimum | supported forecast and horizon test; no synthetic end-to-end optimality fixture selecting 30 | PARTIAL |
| 12 | 60-day optimum | stochastic demo selects 60-day synthetic alternative; oracle agrees | PASS synthetic |
| 13 | Future deadline violation | `test_booking_optimizer.py::test_future_delivery_deadline_rejects_delayed_booking` | PASS |
| 14 | Booking delay invalidates tide | tide tests plus schedule propagation reject loading outside laycan; direct stochastic tide coupling remains supplied-plan only | PARTIAL |
| 15 | Waiting vs lighterage under uncertainty | tide and lighterage tests exist separately; no stochastic joint wait/lighterage fixture | PARTIAL |
| 16 | Transshipment multiple freight sources | transshipment cost tests exist; no stochastic multi-source leg fixture | PARTIAL |
| 17 | Unsupported onward forecast | adapter reject tests exist, but no stochastic leg-specific onward-leg test | PARTIAL |
| 18 | Missing spot | `test_booking_optimizer.py::test_booking_now_requires_spot_and_future_requires_supported_forecast` | PASS |
| 19 | Equal expected costs | `test_stochastic_solver.py::test_stochastic_solver_ties_and_nonanticipativity` | PASS |
| 20 | All infeasible | stochastic positive-probability infeasibility test; deterministic all-infeasible test | PASS |
| 21 | Nonanticipativity | `test_stochastic_solver.py::test_stochastic_solver_ties_and_nonanticipativity` | PASS |
| 22 | Forged costs detected | stochastic oracle and solver forged-cost tests | PASS |
| 23 | Missing moisture | `test_deterministic_costs.py`; `test_forecast_cost_integration.py`; vessel-intake tests | PASS |
| 24 | Operational synthetic rejection | stochastic and deterministic operational-mode tests | PASS |

The partial conditions are genuine implementation boundaries or missing stochastic cross-coverage, not missing deterministic functionality.

<a id="docs-sprint3-port-feasibility-model-md"></a>

### Port Feasibility Model

### Sprint 3 Port Feasibility Model

#### Scope

`evaluate_candidate_feasibility()` enumerates candidate vessel/port/berth
combinations and returns a structured `FeasibilityResult` for each. If a port
requires tide data, the result also identifies the applicable date-matched tide
window. This is deterministic screening only: it does not calculate rates,
costs, expected demurrage, transfers, or an optimal plan.

#### Required reference values

- An effective port draft limit, or an explicitly required, effective tide
  window with allowable draft.
- An identified berth with maximum LOA, maximum beam and explicit commodity
  permissions. A berth type is required when the cargo request specifies one.
- Candidate vessel DWT, usable cargo capacity, LOA, beam, light/laden draft and
  speed.
- Source reference, status/tag, verification state and applicable dates on all
  physical reference records.

The Phase 2.5 port TOML's published design draft, present depth and reference
draft are retained as reference values only. They are never mapped to
`allowable_draft_m`. An empty commodity permission set means no listed
commodity is permitted; `None` means permission is unknown.

#### Evaluation behavior

The evaluator checks:

1. Source eligibility and effective dates for vessel, port, berth and tide
   inputs.
2. Cargo mass in WMT against usable capacity and the draft-derived intake.
3. Allowable draft against light draft and loaded draft.
4. Vessel LOA and beam against explicit berth limits.
5. Vessel DWT against an explicit port DWT limit, when that limit applies.
6. Exact commodity permission, optional vessel-class compatibility and any
   cargo-required berth type.

A tide-required port without an applicable tide window returns
`INSUFFICIENT_DATA`; it does not fall back to a static draft or assume an
unrestricted call. Effective dates are inclusive. Current tide filtering checks
the date overlap; arrival-time/laycan feasibility and selection among tide
slots are deferred to a later solver phase.

#### Status semantics

| Status | Meaning |
|---|---|
| `FEASIBLE` | Every mandatory input is eligible and every evaluated hard limit passes. |
| `INFEASIBLE` | At least one known hard physical limit fails. |
| `INSUFFICIENT_DATA` | A mandatory value, permission, date or applicable tide window is absent or not effective. |
| `UNSUPPORTED` | Reference provenance is not eligible for the selected mode (for example, review-stage data used as operational input). |

When multiple checks apply, a known physical violation takes precedence in the
overall result; individual missing-data checks remain in the result details.
Unsupported references are rejected before their physical numbers are used.
Every rejection includes the failed constraint and, where available, source
provenance and allowed/actual values.

#### Development vs operational mode

Development mode accepts explicitly synthetic fixture records, or fully
verified records. Operational mode accepts only records tagged/statused
`verified`, with explicit effective dates. It also rejects incomplete vessel
and berth particulars. The shipped operational TOML templates remain
research-stage or empty and therefore cannot yield operationally eligible
combinations.

All values under `sprint3/tests/fixtures/` are synthetic test-only examples,
including Haldia, Paradip, Visakhapatnam and Dhamra dimensions and the Haldia
neap window. They demonstrate rejection logic and are not statements about
real port or vessel limits. The physical result does not imply a matching
Sprint 2 forecast; in particular, no Capesize-Haldia forecast is generated.

<a id="docs-sprint3-recommendation-response-guide-md"></a>

### Recommendation Response Guide

### Recommendation Response Guide

An optimal response means the solver proved the best objective among the
explicit generated candidate set. A feasible status is not a proof of global
optimality. Infeasible, unsupported and insufficient-data responses contain
no selected plan.

Synthetic classification is preserved separately from solver status.

The stochastic evidence file uses the same flat response envelope as the
deterministic example. Each `expected_*` cost component is probability-weighted
across the selected plan's scenarios. Sum the components **excluding**
`expected_total` (a subtotal, not an additional charge) to reconcile to
`expected_cost`.

Generated stochastic responses now optionally serialize selected scenario
weights and component costs as `scenario_costs`, making expected-cost and
demurrage reconciliation auditable without a separate solver trace.

<a id="docs-sprint3-reference-data-catalog-md"></a>

### Reference Data Catalog

### Sprint 3 Reference Data Catalog

#### Status conventions

This catalog separates source-provided reference values from operationally
verified constraints. A value is usable only for its stated scope. `Review
value` and `research-stage` entries must not establish production feasibility.
The Action Plan instructs the team to verify every `[Verify]` value against a
primary source before mentor-facing results (p. 2).

#### Vessel classes and candidate particulars

| Class / record | Value | Unit | Source | Verification / assumptions |
|---|---:|---|---|---|
| Capesize typical range | DWT 120,000-200,000; laden draft 16-18 | tonnes; m | Action Plan §6.3, p. 7 | Review value, marked `[Verify]`; not an individual vessel or capacity guarantee. |
| Panamax typical range | DWT 60,000-80,000; laden draft 12-14.5 | tonnes; m | Action Plan §6.3, p. 7 | Review value, marked `[Verify]`; no LOA/beam/light-draft specifics. |
| Supramax/Handymax combined range | DWT 35,000-60,000; laden draft 10-12.8 | tonnes; m | Action Plan §6.3, p. 8 | Review value; source does not allocate values between the two subclasses. |
| Handymax / Supramax individual particulars | Not supplied | — | Action Plan §§3.2 and 6.3, pp. 4, 8 | Keep separate class fields missing; do not copy the combined range into each class. |
| Capesize synthetic scenario | Nominal DWT 150,000; cargo 120,000 | tonnes | `Data Collection/08_Code_and_Handover/scripts/capesize/capesize_config.json` | Assumed research-series inputs for Paradip and Visakhapatnam. Not vessel-specific hydrostatics or verified usable capacity; no Haldia scenario. |
| Existing Panamax route examples | Nominal DWT 72,000; scenario cargo 55,000-60,000 | tonnes | `Data Collection/05_Port_and_TradeLane/route_configuration.csv` | Candidate scenario values only; not a general Panamax profile or observed fixture. |

No verified vessel-specific LOA, beam, arrival/laden/light draft, hydrostatics,
TPC, bunkers/stores adjustment, usable capacity, speed, fuel consumption or
daily cost was identified. The record-level gaps are in
[`sprint3/config/vessel_specs.toml`](../config/vessel_specs.toml).

#### Port and berth reference values

The existing export contains 13 berth rows, all `partially_verified`. These
are source-backed research references but may be conditional or stale.
`allowable_draft_m` remains blank for Haldia because design draft/current depth
is not a current allowable vessel draft. The 13 entries and full provenance
are in [`port_berth_constraints.toml`](../config/port_berth_constraints.toml).

| Port / berth family | Repository value | Unit | Source | Status / caveat |
|---|---|---|---|---|
| Haldia New Berths 1-3 | Design draft 10.0, 12.2, 12.2; present depth 7.1, 8.1, 9.1; LOA 238, 239, 239; design maximum DWT 75,000 | m; tonnes | `berths_read_only_export.csv`, `002_seed_berths_research.sql`; Syama Prasad Mookerjee Port Authority FY2024-25 report | Partially verified. Design draft and depth are not allowable draft; LOA/DWT need current operating confirmation. |
| Haldia general review range | About 7.5-8.5 draft | m | EPAM review §3B; Action Plan §§1.2, 6.3, pp. 2, 7 | Review value only; no slot/berth-specific current draft. |
| Paradip New Coal Import Berth | Published reference draft up to 16.0; LOA up to 300 | m | `berths_read_only_export.csv`, `002_seed_berths_research.sql`; Paradip Port Authority berth specifications | Partially verified; tide/arrangement conditioned. |
| Paradip coal berths 05-08 | Published reference draft 14.5; LOA 300 | m | Same repository export/seed and port authority reference | Partially verified; current conditions and berth-specific permission still apply. |
| Visakhapatnam EQ1 / EQ7 | Published reference draft 14.5; LOA 240 | m | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; beam absent. |
| Visakhapatnam WQ2 / WQ3 | Published reference draft 13.5; LOA 240 | m | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; beam absent. |
| Visakhapatnam VGCB | Published reference draft 18.1; LOA 300; berth design DWT 200,000 | m; tonnes | Repository export/seed; Visakhapatnam Port Authority particulars | Partially verified; draft is tide/operating conditioned; design DWT is not an individual vessel limit. |
| Dhamra | No port/berth record in inspected Sprint 1 reference export | — | Action Plan §3.1 p. 3 says no Dhamra berth data; repository `README.md` | Missing. Do not invent a berth, allowable draft or port ID. |

The Plan's draft ranges and seeded `max_draft_m` values are not automatically
interchangeable. The reference export deliberately leaves Haldia allowable
draft empty. Beam limits, current channel/UKC restrictions, dated berth
availability and current permission by vessel/commodity are not supplied.

#### Tide windows and waiting

No date-specific source tide table, tidal slot or current allowable-draft
schedule is present in the inspected repository. The Plan requires at least
six Haldia/Sandheads spring/neap slots (task DM-6, p. 10), but supplies no
actual timestamps or validated window values.

| Value | Source | Status |
|---|---|---|
| S1 neap-tide limit: 7.8 m | Action Plan §9, p. 11 | Acceptance scenario condition only, not a tide observation or general port limit. |
| Example spring increase: `+0.7 m` | Action Plan §6.5, p. 9 | Explicitly an example marked `[Verify]`; not populated as data. |
| Six or more slots | Action Plan task DM-6, p. 10 | Requirement; no corresponding sourced rows exist. |

[`tide_windows.toml`](../config/tide_windows.toml) intentionally
has no operational records.

#### Costs and congestion

| Cost / scenario input | Value | Unit | Source | Status / caveat |
|---|---:|---|---|---|
| Demurrage review range | 20,000-40,000 | USD/day | EPAM review §2; Action Plan §§6.4 and 7 DM-4, pp. 8, 10 | Broad mentor/review range, not a port tariff or contract rate. |
| Vessel hire sensitivity | 20,000-35,000 | USD/day | Capesize research README, “Anchor review” | Assumed illustrative round-voyage sensitivity; not an actual quote. |
| Fuel consumption sensitivity | 43 | tonnes/day | Same repository README | Assumed illustrative vessel value, not tied to an eligible vessel. |
| Fuel price sensitivity | 500-700 | USD/tonne | Same repository README | Assumed illustrative sensitivity; no VLSFO quote/contract. |
| Port/other cost sensitivity | 200,000-450,000 | USD/round voyage | Same repository README | Combined rough assumption, not a separated port, handling or transfer tariff. |
| Paradip congestion stress | Wait greater than 5 days at 15% | days; scenario weight | Action Plan §9, p. 12 | S5 test condition only; other scenario values and the complete distribution are missing. |
| Congestion labels | Normal, moderate, severe | — | Action Plan §6.6, p. 9 | Example scenario names; no wait values or marginal probabilities supplied. |

No verified port/berth dues, handling tariff, laytime, despatch, waiting charge,
lighterage/transshipment tariff, barge capacity, transfer loss or commodity
handling rate is in the reviewed repository. Assumed sensitivities are kept
out of the production cost `records` in
[`operational_costs.toml`](../config/operational_costs.toml).

#### Forecast provenance and scenario weights

- Current verified database: 21,912 freight observations across 12 scenarios.
- Frozen forecast support: 12 trained route/vessel/commodity combinations at
  30 and 60 days; outputs are positive, ordered Q10/Q50/Q90 in `USD/DMT`.
- Target data is synthetic; BDI/BPI inputs are synthetic proxies.
- Four Capesize series are synthetic and limited to Paradip and
  Visakhapatnam; no Capesize-Haldia forecast is supported. The Action Plan's
  older dependency text (§3.2, p. 4) and BCI/BPI proxy proposal (§6.3, p. 8)
  do not supersede the verified frozen-model contract.
- Plan-defined quantile point weights are Q10 0.30, Q50 0.40, Q90 0.30:
  total 1.00. This is a discrete scenario approximation, not an empirically
  estimated forecast mean.
- Freight/congestion independence is not specified. Joint probabilities are
  blocked until dependence and a complete congestion distribution are
  approved.

See [`stochastic_scenario_weights.toml`](../config/stochastic_scenario_weights.toml)
and [FORECAST_INTEGRATION_CONTRACT.md](#docs-sprint3-forecast-integration-contract-md).

#### Unit conventions and source tags

The forecast rate is `USD/DMT`. Cargo must declare `WMT` or `DMT`. Convert
`WMT` to `DMT` only with a measured moisture fraction and named basis:
`DMT = WMT * (1 - moisture_fraction)`. No moisture value or conversion basis
was found for the acceptance cases. Preserve `verified`, `research_stage`, `review_value`, `assumed`, `synthetic`,
and `derived_proxy` as distinct source tags; never
promote a candidate/reference value to verified based on numerical
plausibility.

#### Requirement-to-config mapping

| Data structure | Location | Current populated values |
|---|---|---|
| Vessel class research ranges and synthetic scenario-only particulars | `sprint3/config/vessel_specs.toml` | Action Plan class ranges and explicitly labelled repository scenario inputs; unknown vessel particulars blank. |
| Berth source/reference limits | `sprint3/config/port_berth_constraints.toml` | 13 partially verified existing berth rows and separate review-only port ranges; allowable current limits remain blank where unsupported. |
| Tide schedules | `sprint3/config/tide_windows.toml` | Empty operational records; sourced requirements only. |
| Cost inputs | `sprint3/config/operational_costs.toml` | Review demurrage range and isolated assumed sensitivity ranges; no production tariffs. |
| Congestion scenarios | `sprint3/config/congestion_scenarios.toml` | S5 stress condition only; incomplete and not calibrated. |
| Scenario weights | `sprint3/config/stochastic_scenario_weights.toml` | Plan quantile weights sum to 1; congestion/joint weights blocked. |
| Acceptance definitions | `sprint3/config/acceptance_scenarios.toml` | S1-S10 business logic, explicit unknowns and `not_run` status. |

#### Additional Sprint 3 datasets

The [source manifest](source_manifest.json) catalogs the
vessel and demurrage CSVs. Both were received, structurally validated and
screened; DWT bands and implied demurrage rates are derived research data.
Neither input is source-verified or operationally approved. Original publisher,
extraction date, license, dimensional semantics and contract linkage are not
established. Neither input supplies a lighterage tariff.

#### Sprint 3 closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](#cleanup-and-integrity) record
current statuses. Published [transfer charge components](#docs-sprint3-lighterage-model-md)
and [Dhamra design references](#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

<a id="docs-sprint3-repository-audit-md"></a>

### Repository Audit

### Sprint 3 Repository Audit

#### Scope and repository state

Audit performed on branch `feature/sprint3-optimization`, created from
`240b7b1` (`main` / `origin/main`, the Sprint 2 merge head). The worktree
already contained untracked `verification_output/` evidence before this audit;
it was left untouched. No database connection, database write, notebook
change, model retraining, dependency installation, commit, or push was made.
The repository-root `.env` was not read or copied.

The Sprint 3 readiness report and forecast contract were read:

- [`verification_output/SPRINT3_READINESS_REPORT.md`](../../verification_output/SPRINT3_READINESS_REPORT.md)
- [`verification_output/sprint2_diagnostic/sprint3_forecast_contract.md`](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md)

**Phase 1 source status:** the Action Plan and EPAM review were unavailable
during this initial audit. They were subsequently added under
[`references/`](../docs/references) and read during Phase 2.5. The Action Plan is
draft v1.0 dated 27 November 2026 and says it is for team/mentor review; final
approval is not evidenced by the PDF. The exact S1-S10 business logic and
citations now appear in [REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md).

#### Existing capabilities and reusable components

| Area | Existing asset | Reuse / limitation |
|---|---|---|
| Forecast inference | `FreightForcasting/forecast_inference.py` | Reuse the frozen `ForecastInference`; it validates its bundle and calibration sidecar and predicts only at its supported horizons. Do not retrain, replace, or change it. |
| Forecast features and horizons | `FreightForcasting/freight_features.py` | Reuse the existing 30-feature order and 30/60-day horizon definitions. Preserve point-in-time feature requirements. |
| Data loading and provenance | `FreightForcasting/freight_data.py` | Reuse the validated, read-only database and research-CSV loaders and their provenance checks. |
| Forecast verification | `FreightForcasting/verify_capesize.py` | Reuse as a regression check; it compares DB/CSV data and forecast behavior. |
| Relational reference data | `Data Collection/04_Database/sql/001_schema.sql` | Existing `ports`, `berths`, `trade_lanes`, `lane_distances`, `data_sources`, freight and market observations support reference joins. Do not alter the base schema. |
| Route and berth research | `Data Collection/05_Port_and_TradeLane/route_configuration.csv`, `berths_read_only_export.csv`, `Data Collection/04_Database/sql/002_seed_berths_research.sql` | Research-only candidates with explicit limitations; not enough to assert operational feasibility. |
| Ingestion and provenance patterns | `Data Collection/08_Code_and_Handover/scripts/` | Reuse source registration, validation, transaction, and provenance conventions for any later additive ingestion. |
| Existing predictive risk output | `FreightForcasting/data/processed/forecasts/risk_reward_probability_matrix.json` | Illustrates a JSON-export pattern, but is not an optimization decision API or an acceptable source of cost assumptions. |

##### Forecast support boundary

The frozen model has 12 trained route/vessel/commodity combinations and
supports horizons of 30 and 60 days. All forecast values are `USD/DMT`; the
target data is synthetic and BDI/BPI inputs are synthetic proxies. The
supported combinations must be read from the validated trained-scenario
contract, not extrapolated from candidate route configuration. Capesize to
Haldia and every untrained combination must return a typed unsupported-case
result. No Capesize Haldia forecast may be fabricated.

The readiness report classifies functional readiness as **ready with
limitations**, strict Sprint 2 serialized-booster equality as **failed**, and
real-market validation as **blocked**. Numerical forecast verification does
not make the synthetic rates operational market estimates.

#### Data model and operational constraints found

The database schema already contains source-aware port, berth, lane, distance,
freight, market, ingestion, and validation records. The current berth research
export has 13 rows, all `partially_verified`. Haldia rows intentionally have
no loaded allowable draft: reported design draft and present depth are not
current allowable vessel drafts. Paradip and Visakhapatnam draft values have
tide or operating-condition qualifications. The route configuration has
candidate lanes, assumed coordinates, derived distance proxies and scenario
quantities; it is not evidence of booked voyages or verified navigational
distances.

The inspected schema and exports do not provide a complete, current set of:

- Individual vessel particulars and usable cargo capacity, including draft,
  LOA, beam, DWT and any other mandatory class/berth restrictions.
- Date-specific allowable drafts, tidal predictions/windows, channel limits,
  current berth availability, and verified vessel/berth/commodity permission.
- Port/berth handling rates, laytime terms, demurrage, waiting, port, lighterage,
  transshipment and transfer-loss costs.
- Cargo moisture basis for converting wet tonnes (WMT) to dry metric tonnes
  (DMT).
- Current, approved market observations for a real-world expected-freight
  objective.

These are input-data blockers, not values to be inferred from vessel class,
design depths, proxy distances, or assumed scenario quantities.

#### Python and OR-Tools / SCIP feasibility

At Phase 1 audit time, the project-local interpreter reported Python
`3.13.17` on Apple Silicon (`arm64`); OR-Tools was not installed and
`requirements.txt` did not declare it. A non-installing binary-only pip
resolution check selected
`ortools-9.15.6755-cp313-cp313-macosx_11_0_arm64.whl`, so a compatible Python
3.13 ARM64 wheel is available. The upstream macOS installation guide documents
Python 3.8+ and tested Intel/Apple Silicon configurations. Sources:

- [OR-Tools macOS pip installation](https://developers.google.com/optimization/install/python/pkg_mac)
- [OR-Tools Python installation options](https://developers.google.com/optimization/install/python)
- [OR-Tools MIP example and SCIP usage](https://developers.google.com/optimization/mip/mip_example)

Phase 2 subsequently installed OR-Tools 9.15.6755 and pytest 9.2.0 from
`sprint3/requirements.txt` without changing the existing base pins. `pip
check` passed, the `SCIP` backend was available as SCIP 10.0.0, and a
known-optimum integer program passed. A separate SCIP license review remains
before production use. Upstream documentation notes that some third-party
solver configurations may require a source build; the tested wheel satisfied
this environment's SCIP requirement.

#### Proposed additive component set

The component locations below are proposals, not files created by this audit.
Full contracts, dependencies and verification criteria are in
[`TECHNICAL_ARCHITECTURE.md`](#docs-sprint3-technical-architecture-md).

| Proposed component | Purpose |
|---|---|
| `sprint3/optimization/cargo_request/schemas.py`, `vessel_intake.py` | Typed provenance/forecast status contracts and fail-closed required-field validation. |
| `sprint3/optimization/freight_forecasting/forecast_adapter.py` | Interface to the frozen forecast contract; implementation remains future work. |
| `sprint3/optimization/reference_data/data_loader.py` | Read-only reference-data loader interface; implementation remains future work. |
| `sprint3/optimization/optimization/solver.py` | SCIP capability factory; no maritime model is implemented. |
| `sprint3/optimization/independent_verification/oracle.py` | Independent brute-force verification interface; enumeration remains future work. |
| `sprint3/optimization/final_recommendation/explainer.py`, `api_contract.py` | Explainability/API contract interfaces; no HTTP/Sprint 4 service. |
| `Data Collection/04_Database/sql/004_sprint3_optimization.sql` | Future additive migration for missing source-backed inputs and run/decision audit records; do not apply until approved. |
| `Data Collection/08_Code_and_Handover/scripts/ingest_optimization_reference.py` | Future validated ingestion of approved reference data; no synthetic fillers. |
| `sprint3/tests/` | Initial config, missing-data, SCIP, SQL-structure, import and forecast regression tests; Action-Plan acceptance tests remain blocked. |

The existing forecasting, ingestion, and database behavior remains unchanged.
Phase 2 added a provisional migration and dependency manifest. Phase 2.5
revised migration 004 against the newly readable requirements and applied the
complete applicable Sprint 1 initialization path plus migration 004 twice on
a new disposable database. The verified database remains untouched. The full
solver remains unimplemented.

#### Highest-priority blockers and risks

1. **Draft approval / cross-sprint mismatch:** confirm the draft Action Plan
   and reconcile its outdated Sprint 2 inventory with the current frozen
   model before treating its values as an approved execution baseline.
2. **No verified operational feasibility data:** obtain effective-dated
   vessel, port, berth, tide, and channel restrictions before allowing a
   physical-feasibility claim.
3. **No complete cost/stochastic model:** Plan-defined Q10/Q50/Q90 point
   weights exist, but congestion weights and freight/congestion dependence
   do not. Handling, waiting, port, demurrage and transfer tariffs are absent.
4. **WMT/DMT ambiguity:** conversion requires a cargo moisture value and
   declared moisture basis; otherwise reject rather than assume.
5. **Forecast evidence limitations:** synthetic targets/proxies and the
   unresolved Sprint 2 strict serialization failure prohibit presenting
   results as validated market forecasts.
6. **Operational readiness:** SCIP is installed and passed a toy solver test,
   but that does not validate maritime inputs or a complete solver.

Until blockers 1–5 are resolved, no production recommendation or
operational-feasibility claim is allowed.

<a id="docs-sprint3-requirements-traceability-md"></a>

### Requirements Traceability

### Sprint 3 Requirements Traceability

#### Readability and source status

Both requested references were opened and read locally:

- [FreightIQ_Sprint3_Action_Plan.pdf](../docs/references/FreightIQ_Sprint3_Action_Plan.pdf) — PDF 1.4, 15 pages, draft v1.0 dated 27 November 2026; its cover says it is for team and mentor review.
- [02_Team_Binary_FreightIQ_Review.md](../docs/references/02_Team_Binary_FreightIQ_Review.md) — readable Markdown with numbered sections and subsections.

The Action Plan says every value marked `[Verify]` must be confirmed against a primary source before it is used in a result shown to mentors (p. 2). The document is treated as the requested requirements source, but its own draft label means final approval is not evidenced by the PDF itself.

#### Sprint 3 objective and deliverables

| Requirement | Source and location | Trace / status |
|---|---|---|
| Build a physical-constraint maritime optimizer taking commodity, tonnes and laycan plus a Sprint 2 probabilistic freight forecast; return the cheapest feasible vessel class, port, handling mode, and book-now/wait choice while respecting draft, LOA, beam and tide and pricing expected demurrage. | Action Plan §1.1, p. 2 | Target design; cannot claim operational feasibility until source data gaps close. |
| Deliver a mathematical optimization solver matching cargo volume to the optimal vessel class and port. | Action Plan §1.2, p. 2; EPAM review §4 Sprint 3 row | Solver deliverable. |
| Correctly select Capesize vs Panamax vs lighterage across ten challenging scenarios and enforce draft/LOA. | Action Plan §1.2, p. 2; EPAM review §4 | Ten source-defined cases transcribed in `sprint3/config/acceptance_scenarios.toml`; numerical results are not present in the source and remain unrun. |
| Use OR-Tools MPSolver (`pywraplp`) with SCIP; continuous costs make MPSolver a better fit than CP-SAT, with CP-SAT documented as an alternative. | Action Plan §1.3, p. 2 | Existing environment has SCIP; this phase does not build the maritime model. |
| Add a brute-force oracle independent of the MILP implementation and compare every test; disagreement is a defect. | Action Plan §1.3, p. 3; §§6.1, 7 OP-1/OP-3/VL-2, pp. 7, 9-10 | Required for Phase 3+; not implemented here. |
| Return an explainable plan, cost breakdown, binding constraints and runner-up option/cost gap. | Action Plan §1.3, p. 3; §7 OP-8, p. 10 | Contract requirement; no solver result exists yet. |
| Tag every parameter as verified, review-value, assumed or synthetic; label results using synthetic freight indicative and do not present savings as real. | Action Plan §1.3, p. 3; §12.1, p. 13 | Reflected in TOML provenance fields and gaps; no savings result produced. |
| Prepare a stable Sprint 4 JSON contract and store runs/results with traceable inputs. | Action Plan §§6.1-6.2 and 12.2, pp. 7, 13; §13.1, p. 14 | Existing schema is revised to carry outputs and audit fields; API implementation remains future work. |

#### Mathematical and operational requirements

| Requirement | Source and location | Required interpretation |
|---|---|---|
| MILP objective: ocean freight + lighterage/bunkering + expected demurrage penalty. | Action Plan §1.2, p. 2; §6.4, p. 8; EPAM review §3B | Action Plan also lists voyage/bunker, port dues and waiting cost. See [MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md). |
| Decision dimensions: cargo parcels, vessel options/classes, discharge ports, direct/lighterage/transshipment modes, tide/time slots, stochastic scenarios, and booking time now/+30/+60 days. | Action Plan §6.4, p. 8 | Model candidate tuples only after sourced compatibility checks. Forecast horizons remain 30/60 days; booking-now input needs a supported current rate. |
| Assignment: every parcel assigned once to a vessel/port/mode/booking time, with explicit unserved slack rather than silently dropping infeasible cargo. | Action Plan §6.4 C1, p. 8 | Infeasibility must be returned explicitly. |
| Draft/intake: direct cargo quantity cannot exceed the vessel's cargo intake at allowable draft; lighterage amount covers the shortfall and is bounded by lighter capacity. | Action Plan §6.4 C2-C3 and intake formula, p. 8 | Linear draft model is explicitly a simplification; vessel hydrostatics/TPC is preferred future evidence. |
| LOA and beam are hard berth limits; impossible combinations are excluded and auditable. | Action Plan §6.4 C4, p. 8; EPAM review §3B | Never select an oversized vessel because of a cheaper rate. |
| Tide-slot choice determines waiting; arrival/ETA plus waiting must fall within laycan. | Action Plan §6.4 C5-C6, p. 8; §6.5, p. 9 | Requires valid slot, sailing distance/speed and date bounds. |
| Expected demurrage is linearized with nonnegative excess laytime `e >= wait + waiting + discharge - laytime`; minimizing the penalty makes it equal the positive overrun. | Action Plan §6.4 C7, p. 9; Appendix B Q2, p. 15 | Requires sourced laytime and demurrage terms and scenario waits. |
| Commodity must be compatible with berth type, including mechanized/manual coal-berth differences. | Action Plan §6.4 C8, p. 9 | Missing permission is not permission. |
| Transshipment is via a deep-water port (example Dhamra) with added coastal/barge cost and delay. | Action Plan §6.4 C9, p. 9; EPAM review §3B | Dhamra berth and transfer data are absent from the inspected repository; remain blocked. |
| Scenario infeasibility must return a reasoned result, not a crash or violating plan. | Action Plan §7 OP-9, p. 10; S10 §9, p. 12 | Must include binding/violated constraints where determinable. |
| Independent verification beyond the ten cases: monotonic draft/lighterage and demurrage/cost properties, randomized small-instance oracle checks, and independent feasibility re-check of each returned plan. | Action Plan §9, p. 12 | Future tests must be independent of MILP helper logic. |

#### Vessel, port, tide and transfer requirements

| Requirement | Source and location | Evidence / limitation |
|---|---|---|
| Distinguish Capesize, Panamax, Supramax/Handymax and lighterage/barge options; include capacity, light/laden draft, LOA, beam, speed, fuel use, daily cost and source. | Action Plan §§6.2-6.3, pp. 7-8 | Class ranges are marked `[Verify]`; no individual vessel profile is supplied. |
| Capesize typical DWT 120,000-200,000 t and laden draft 16-18 m; Panamax 60,000-80,000 t and 12-14.5 m; combined Supramax/Handymax 35,000-60,000 t and 10-12.8 m. | Action Plan §6.3, pp. 7-8 | Review-stage class ranges only. The combined range is not split into separate class values. |
| Haldia is shallow/tidal with review draft around 7.5-8.5 m and LOA limits; compare Sandheads lighterage with Dhamra transshipment. | EPAM review §3B; Action Plan §§1.2, 6.3, 6.5, pp. 2, 7, 9 | Range is not a current berth/tide limit. S1's 7.8 m is a test condition only. |
| Paradip has mechanized/manual coal berth differences, review draft about 14.5 m, and demurrage schedules. | EPAM review §3B; Action Plan §§6.3, 7 DM-1/DM-4, pp. 7, 9-10 | Existing berth records are partially verified and conditional. |
| Verify Haldia, Paradip and Visakhapatnam limits; add Dhamra. Each berth needs sourced draft, LOA, beam and type. | Action Plan §3.2 and tasks DM-1/DM-6, pp. 4, 9-10 | Dhamra and beam values are missing. Current allowable draft and tide data are not equivalent to design draft/current depth. |
| Haldia/Sandheads tide model must include spring/neap slots; DM-6 calls for at least six slots. | Action Plan §§6.2, 6.5 and task DM-6, pp. 7, 9-10 | No dated tide table was found. The example `+0.7 m` spring increment is explicitly `[Verify]`, not a value to populate. |
| Waiting economics compare lighterage cost for shortfall against waiting/vessel daily cost and expected demurrage risk. | Action Plan §6.5, p. 9; EPAM review Socratic Q1 | Costs/tides are missing; break-even cannot yet be calculated. |
| Lighterage/transshipment require actual compatible capacity, transfer time/delay and cost; Sandheads is an anchorage and must not be invented as a port master record. | Action Plan §§6.2, 6.4 C2-C3/C9, pp. 7-9; EPAM review §3B | Transfer service data and Dhamra reference data remain absent. |

#### Stochastic forecast coupling

| Requirement | Source and location | Status / caveat |
|---|---|---|
| Use Q10/Q50/Q90 as a three-point scenario approximation with weights 0.3/0.4/0.3, crossed with a small set of port-congestion scenarios. | Action Plan §§1.3, 5.1 and 6.6, pp. 3, 6, 9 | The three weights sum to 1.0. They are an explicit Swanson-type approximation, not probabilities inferred from quantile labels. |
| Include 2-3 port congestion scenarios (examples normal/moderate/severe); expected-cost weights for each port's complete distribution sum to one. | Action Plan §6.6, p. 9; task DM-4, p. 10 | No complete congestion values/probabilities are supplied. S5 alone specifies a >5-day Paradip condition with 15% weight. |
| Cross freight and congestion scenarios in a two-stage/scenario-based optimization and report expected demurrage. | Action Plan §§1.3, 6.1, 6.6, pp. 3, 7, 9; EPAM review §§2.3, 3A | The Plan does not specify whether freight and congestion are independent. Do not multiply marginal weights until a dependence/joint-weight policy is approved. |
| Distinguish the weighted discrete expected cost from an empirically/statistically established forecast mean; retain synthetic-data labels. | Action Plan §§1.3, 6.6, 10.2, pp. 3, 9, 12; EPAM review §3A | The discrete weighted rate is a model approximation only. It is not a calibrated predictive mean or real-market expectation. |
| For wait/book, report probability rate falls and expected saving, with additional delay/demurrage risk; horizons only 30/60 days. | Action Plan §6.6 and task OP-7, pp. 9-10; EPAM review §3A | Requires a current rate, supported forecast tuple, complete scenario policy and laycan. Do not extrapolate to other horizons. |
| Calibration caveat in the Action Plan: old Sprint 2 coverage values and suggested interval widening/±25% sensitivity. | Action Plan §§3.2, 6.6 and task CO-4, pp. 4, 9-10 | These values predate the current Capesize-inclusive frozen bundle. Current Sprint 2 evidence is authoritative for runtime; do not alter/retrain models in this phase. |

#### Baseline and savings evidence

| Requirement | Source and location |
|---|---|
| Freeze baseline definition before viewing results (Day 10). | Action Plan §10, p. 12; schedule Day 10, p. 11 |
| B0 naive spot: book immediately at as-of rate with default Panamax and Paradip, no tide/lighterage optimization, pay realized demurrage. | Action Plan §10.1, p. 12 |
| B1 rule-of-thumb: largest class allowed by port draft, book immediately, lighter only if draft is violated. | Action Plan §10.1, p. 12 |
| Compare both baselines with FreightIQ MILP; run same synthetic as-of dates (example monthly 2022-2025) and S1-S10. | Action Plan §§10.1-10.2, p. 12 |
| Report average/median cost per tonne, total cost, demurrage cost, share of runs cheaper and spread; label every figure `indicative - synthetic freight data`. Do not claim 10-15% savings unless measured. | Action Plan §10.2, p. 12; EPAM review §5 Q3 |
| Real-data replay with CEA stocks/DGCIS imports is backlog work until real freight data is obtained. | Action Plan §§2, 10.2 and 13.3, pp. 3, 12, 14; EPAM review §3C |

#### The ten acceptance scenarios

These are the Action Plan's exact IDs and business-logic expectations. Numeric
inputs are not supplied unless shown. The Plan says to verify port limits and
vessel specs before freezing the tests (§9, p. 11). The configuration records
source-defined behavior separately from solver/oracle numbers and all have
`execution_status = "not_run"`.

| ID | Source scenario | Source-defined pass behavior | Citation |
|---|---|---|---|
| S1 | Haldia, Panamax parcel, neap tide, allowable draft 7.8 m | Report shortfall tonnes, lighterage cost, waiting cost, choose the cheaper supported option and print break-even; no direct full-laden Panamax call. | Action Plan §9, p. 11; mechanics §6.5, p. 9 |
| S2 | Large coking-coal parcel (Capesize-scale) for Haldia region | Reject direct Capesize-Haldia; use transshipment/deep-water discharge with cost, or a smaller class if cheaper. | Action Plan §9, p. 11 |
| S3 | Paradip mechanized coal berth vs manual berth | Assign coking coal only to a compatible berth and distinguish expected demurrage by berth. | Action Plan §9, p. 12 |
| S4 | Visakhapatnam vessel above LOA/beam limit | Exclude oversized vessel even if cheaper and log the violated limit. | Action Plan §9, p. 12 |
| S5 | Paradip congestion above 5 days with 15% probability | Include expected demurrage; may shift port if supported congestion cost exceeds freight difference. | Action Plan §9, p. 12 |
| S6 | Q90 freight spike at +30 days vs falling Q50 | Output P(rate falls) and expected saving; book now or wait while respecting laycan. | Action Plan §9, p. 12 |
| S7 | Tight laycan, rates high | Waiting is infeasible; book now and flag savings forgone due to deadline. | Action Plan §9, p. 12 |
| S8 | Small parcel (about 40,000 t) | Smaller class (Supramax/Handymax) beats Panamax/Capesize after deadfreight and size economics. | Action Plan §9, p. 12 |
| S9 | Bay of Bengal cyclone: 3-day port closure | Treat closure as congestion stress, recompute plan and show cost increase against base case. | Action Plan §9, p. 12 |
| S10 | No vessel satisfies draft, LOA and laycan together | Return reasoned no-feasible-plan with constraints; never crash or return a violating plan. | Action Plan §9 and task OP-9, pp. 10, 12 |

Cargo sizes, most commodities/routes, candidate vessel particulars, many port
identities and all numerical outcome values are unspecified by the source.
They remain missing in TOML rather than being invented.

#### Milestones, gates and acceptance criteria

| Milestone | Required outcome | Citation |
|---|---|---|
| Day 1-2 | Dependency/data checks and core learning; draft MILP, confirm Sprint 1/2 inputs. | Action Plan §8, pp. 10-11 |
| Day 3, Gate G1 | Peer-reviewed/signed-off MILP specification, schema and input contract; ready-check. | Action Plan §8, p. 11 |
| Day 6 | Deterministic constraint engine; sourced scenario distances/tide slots and vessel proxy work; 3 simple cases. | Action Plan §8, p. 11 |
| Day 7, Gate G2 | Constraint unit tests and oracle check; lighterage/transshipment begins. | Action Plan §8, p. 11 |
| Day 8 | Haldia Q1 answered numerically; stochastic layer starts; mentor review. | Action Plan §8, pp. 11-12 |
| Day 10, Gate G3 | End-to-end DB + forecast to JSON; baseline definition frozen before result review. | Action Plan §8 and §10, pp. 11-12 |
| Day 13, Gate G4 | 10/10 scenarios pass; baseline comparison documented. | Action Plan §8, p. 11 |
| Day 15 | Demo, acceptance report, reproducible evidence, defense and Sprint 4 backlog. | Action Plan §8 and §13, pp. 11, 14 |
| Sprint Definition of Done | All 10 tests pass and agree with oracle; draft/LOA/beam proven; forecast/warehouse integrated; every parameter sourced/tagged; baseline frozen and indicative; clean rebuild and limitations documented. | Action Plan §12.1, p. 13 |
| Performance and API handover | Each scenario under 10 seconds; stable JSON with plan, costs, risks, binding constraints, runner-up, source tags; fast what-if handover. | Action Plan §§7 VL-5/HO-1 and 13.1, pp. 10, 14 |

The Plan budgets 306 person-hours against approximately 330 hours (about 93%),
with cut order VL-5, VL-4, OP-7, then CO-4; it explicitly says not to cut
DM-1, OP-3 through OP-6, VL-1, VL-2 or VL-3 (§7, p. 10). If 15 days are
calendar days, it keeps gates and drops “Should” tasks (§8, p. 10).

#### EPAM mentor recommendations

| Recommendation | Source | Sprint 3 response |
|---|---|---|
| Formalize data pipeline/provenance early because Baltic Exchange fixtures and commercial AIS feeds are paywalled; public reports/open AIS are proxies, not equivalent evidence. | EPAM review §2, “Proprietary Data Paywalls vs Public Proxies” | Keep source identity, data type and limitations attached; never promote proxy data to verified market truth. |
| Replace point forecasts with Q10/Q50/Q90 quantiles or Monte Carlo; supply risk/reward probability matrix. | EPAM review §3A | Scenario engine/reporting; values must retain synthetic provenance. Matrix UI is Sprint 4. |
| Couple forecast and optimization stochastically, balancing lower freight against congestion/demurrage. | EPAM review §2.3; Action Plan §2.3, pp. 3-4 | Weighted scenarios; dependence policy still missing. |
| Implement exact East Coast physical port limits; model Haldia tide locks and Sandheads lighterage vs Dhamra transshipment. | EPAM review §3B | Source-qualified draft/LOA/beam/tide/service inputs are mandatory; current data is incomplete. |
| MILP objective includes ocean freight, lighterage/bunkering and expected demurrage, constrained by draft/tide, beam and laycan. | EPAM review §3B | Formalized in [MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md). |
| Build five-year 2020-2025 market replay using CEA coal stocks, DGCIS import volumes and historical Baltic trends; compare demurrage/charter costs. | EPAM review §3C | Action Plan narrows Sprint 3 to synthetic 2021-2025 replay; real-data replay remains backlog. |
| Defend Haldia neap-tide 7.8 m wait-vs-lighterage choice and define a baseline for the 10-15% savings question. | EPAM review §5 Q1/Q3 | S1 and B0/B1; no numeric answer or savings claim before sourced inputs/results. |
| Acknowledge structural-break detection is absent and use regime events as stress scenarios, not as a claimed detector. | EPAM review §5 Q2; Action Plan §13.2, p. 14 | No drift detector is introduced in Sprint 3. |

The EPAM roadmap's cross-sprint acceptance context is: Sprint 1 warehouse with
3+ years of weekly indices and physical berth constraints; Sprint 2
30/60-day probabilistic forecasting, `<8%` 30-day MAPE and validated 80%
intervals; Sprint 3 ten challenging vessel/port scenarios with draft/LOA
enforced; Sprint 4 interactive what-if dashboard (EPAM review §4). The
current Sprint 2 evidence is synthetic and has a separate strict
serialization failure; do not treat the roadmap target as proof of
real-market validity.

#### Cross-sprint reconciliation and blockers

The Action Plan's dependency inventory (§3.2, p. 4) describes Sprint 2 as
having no packaged model, only eight non-Capesize series, no inference API
and unresolved units. That snapshot is stale relative to the verified
workspace: the frozen model is available for 12 combinations at 30/60 days,
predicts positive ordered Q10/Q50/Q90 in `USD/DMT`, and includes four
synthetic Capesize scenarios for Paradip/Visakhapatnam. No Capesize-Haldia
combination exists. The Action Plan's proposed BCI/BPI Capesize proxy is not
implemented by that frozen model (BCI is outside its feature contract), and
must not be conflated with a forecast or used to fabricate Capesize-Haldia.
See [SPRINT3_READINESS_REPORT.md](../../verification_output/SPRINT3_READINESS_REPORT.md)
and [sprint3_forecast_contract.md](../../verification_output/sprint2_diagnostic/sprint3_forecast_contract.md).

The Action Plan's listed historical coverage values and CO-4 recommendation
also predate the current bundle and its vessel-specific calibration. No
model change is authorized by this requirements-alignment phase. Sprint 2
strict serialized-booster equality remains failed; real-market validation
remains blocked.

Still blocking a real optimization decision: date-specific current allowable
draft/tide/UKC, current Dhamra port/berth, complete vessel hydrostatics and
usable capacities, beam limits, service capacity/costs, complete port
congestion distributions and joint dependence with freight, tariffs/laytime,
moisture basis when cargo is WMT, and complete scenario inputs. The
provisional SQL schema is revised but not applied to any database.

#### Phase 7 traceability

PASS: typed bounded stochastic records; 0.30/0.40/0.30 freight approximation;
explicit independence/supplied-joint policy; scenario-specific demurrage;
booking alternatives; bounded SCIP complete-plan objective; independent
enumeration oracle; synthetic demo and automated tests.

BLOCKED: calibrated congestion distributions, approved joint dependence,
effective tariffs/laytime, current spot rates, laycan/ETA, operational
source provenance and S1-S10 acceptance inputs. NOT RUN: official
S1-S10 scenarios.

#### Phase 7.5 audit status

- PASS: 24-condition coverage matrix created and missing stochastic adversarial cases added.
- PASS: forged-cost, probability, feasibility and oracle inconsistencies are detected.
- PASS: booking offset schedule propagation and horizon consistency are implemented.
- PASS: supplied-joint marginal validation is implemented.
- BLOCKED: approved operational congestion, joint dependence, spot, tariff and laycan data.
- NOT RUN: official S1-S10 acceptance scenarios.

#### Phase 8 synthetic acceptance status

- PASS: 9 synthetic representable scenarios (S1, S3-S10).
- BLOCKED: S2 because Dhamra transfer data and supported forecasts are absent.
- FAIL: 0 synthetic acceptance fixtures.
- NOT RUN: official/formal operational S1-S10 acceptance.
- BLOCKED: disposable TimescaleDB ingestion testing because the Docker daemon is unavailable.
- BLOCKED: verified database ingestion pending explicit approval.

#### Phase 10 traceability

- PASS: actual-solver recommendation serialization and independent oracle status.
- PASS: cost reconciliation, constraints, runner-up and rejected-candidate structures.
- PASS: NaN/Infinity rejection and null operational readiness gating.
- PASS: versioned JSON Schema validation for request and response examples.
- BLOCKED: stochastic forecast/risk demo fields are not populated by the deterministic explainability demo.
- BLOCKED: operational API readiness pending source, tariff and database verification.

#### Sprint 3 dataset extension

| Requirement | Evidence | Result |
|---|---|---|
| Data receipt, validation, cleaning and derived research outputs | [Dataset validation](DATASET_VALIDATION_RESULTS.json) | PASS for research scope |
| Research/operational separation | Explicit development-only loader; tests under `sprint3/tests`; no changes to operational configuration or fixtures | PASS |
| Verified candidate particulars and contractual commercial inputs | [Updated gap analysis](#docs-sprint3-data-gap-analysis-md) | BLOCKED; no inferred operational parameters or lighterage tariffs |
| S2 and formal operational acceptance | [Acceptance results](scenario_acceptance.json) | S2 BLOCKED; formal S1–S10 NOT RUN |
| Database persistence | [Disposable staging test](regression_logs/disposable_staging.log) | Staging PASS in disposable instance; verified deployment BLOCKED pending approval |

#### Sprint 3 closure supplement

The [closure decision](#reports-sprint3-sprint3-closure-report-md) and
[pending-task register](#cleanup-and-integrity) record
current statuses. Published [transfer charge components](#docs-sprint3-lighterage-model-md)
and [Dhamra design references](#docs-sprint3-data-gap-analysis-md)
remain unapproved for cost/feasibility. Synthetic fixture checks, complete
scenario execution, and formal acceptance are reported separately.

<a id="docs-sprint3-risk-metrics-md"></a>

### Risk Metrics

### Stochastic Risk Metrics

Phase 7 reports expected, minimum and maximum discrete scenario cost,
expected freight, scenario-specific demurrage, probability-weighted standard
deviation and probability over a supplied budget. Extremes are not confidence
bounds.

CVaR is optional and is not implemented in the core objective. No arbitrary
risk-aversion coefficient is used.

<a id="docs-sprint3-s1-s10-fixture-readiness-md"></a>

### S1 S10 Fixture Readiness

### S1-S10 Fixture Readiness

This document separates formal acceptance readiness from synthetic development readiness. No S1-S10 scenario is executed or passed here.

| ID | Objective | Support | Values available | Missing/blocker | Synthetic fixture status |
|---|---|---|---|---|---|
| S1 | Haldia Panamax wait vs lighterage | Tide and lighterage engines; stochastic integration only bounded | 7.8 m scenario condition | Cargo basis, vessel hydrostatics, transfer particulars/cost, laycan, tariffs | SYNTHETIC TEST ONLY |
| S2 | Large Haldia-region parcel; reject Haldia Capesize | Physical constraints, transfer framework | Haldia region/Capesize rejection | Cargo, origin, Dhamra berth/route, smaller-vessel costs | BLOCKED |
| S3 | Paradip berth compatibility | Berth/cargo compatibility | Coking coal compatibility requirement | Berth IDs/types, permission, laytime/demurrage | SYNTHETIC TEST ONLY |
| S4 | Oversize Visakhapatnam vessel | LOA/beam feasibility | Hard limit behavior | Candidate vessel, berth and limits | SYNTHETIC TEST ONLY |
| S5 | Paradip >5-day congestion at 15% | Scenario cost/expected demurrage framework | 15% stress condition | Complete distribution, remaining weights, dependence, tariff | BLOCKED |
| S6 | Q90 +30 spike vs falling Q50 | Frozen supported 30/60 forecasts | 30/60 model outputs | Current spot, exact route/laycan, congestion | SYNTHETIC TEST ONLY |
| S7 | Tight laycan forces booking now | Schedule propagation, infeasibility framework | Alternative/offset model | Exact laycan, ETA, route and rates | SYNTHETIC TEST ONLY |
| S8 | 40,000 t smaller-vessel economics | Candidate vessel cost framework | Approximate 40,000 t | Cargo basis, route, berth, class split/cost | BLOCKED |
| S9 | 3-day port closure | Congestion scenario framework | 3-day stress condition | Port, timing, probability, alternatives/cost | SYNTHETIC TEST ONLY |
| S10 | No feasible vessel/draft/LOA/laycan | All-infeasible deterministic/stochastic status | Expected infeasibility behavior | Complete candidate fixture and constraints | SYNTHETIC TEST ONLY |

Formal acceptance outcome remains NOT RUN for S1-S10. Synthetic fixtures may test code behavior only and must remain separate from operational configuration.

#### Phase 8 execution

Synthetic fixture checksum:
`1c4b8f9366279d4efa152fc9d27679c3aa14a681882b969f82c3cc557c619109`

- Synthetic PASS: S1, S3, S4, S5, S6, S7, S8, S9, S10
- Synthetic BLOCKED: S2
- Synthetic FAIL: 0
- Formal acceptance NOT RUN: S1-S10

<a id="docs-sprint3-sensitivity-analysis-model-md"></a>

### Sensitivity Analysis Model

### Sensitivity Analysis Model

Phase 9 sensitivity cases vary explicitly labelled synthetic parameters.
Current cases include draft, demurrage, congestion, lighterage, deadline and
booking horizon. Variations report cost change and feasibility status.

The sensitivity script is bounded and does not claim a full recalculation
of every physical candidate until each parameter has an actual candidate
evaluator. Synthetic parameter cases must not be interpreted as operational
maritime evidence.

<a id="docs-sprint3-stochastic-correctness-audit-md"></a>

### Stochastic Correctness Audit

### Stochastic Correctness Audit

#### PASS findings

- Frozen forecast adapters retain exact 30/60 horizons and ordered USD/DMT quantiles.
- Freight weights are fixed at 0.30/0.40/0.30 and validated.
- Joint independent probabilities are calculated as freight probability times congestion probability.
- Supplied joint probabilities validate against both freight and congestion marginals.
- Demurrage is recomputed within each scenario.
- Positive-probability infeasible scenarios exclude a stochastic candidate.
- The solver uses one binary variable per complete candidate and cannot switch plans per scenario.
- The oracle independently recalculates joint weights and candidate component/expected cost consistency.
- Operational mode rejects synthetic stochastic candidates.
- Booking schedules now propagate booking, vessel availability, loading, laycan and ETA/deadline fields in a tested helper.

#### FAIL findings corrected

- A candidate with forged expected freight, demurrage or total cost was previously eligible. The production solver and oracle now recompute weighted totals and reject inconsistencies.
- A candidate could have a positive-probability infeasible scenario and remain eligible. It is now excluded.
- Supplied joint distributions did not previously verify marginals. This is now validated.
- Booking offsets did not calculate derived dates. Schedule propagation is now implemented and tested.

#### Remaining BLOCKED items

- No complete approved congestion distribution exists.
- No approved freight/congestion dependence policy exists for real decisions.
- Spot rates, laytime, demurrage tariffs, transfer rates and laycan data are missing.
- Multi-leg stochastic freight-rate dependence is not implemented as a calibrated joint model.
- Haldia/Dhamra/unsupported forecast mappings remain blocked.
- Candidate generation remains bounded by supplied complete plan IDs; it does not automatically enumerate every vessel/port/tide/booking combination.

<a id="docs-sprint3-stochastic-optimization-model-md"></a>

### Stochastic Optimization Model

### Stochastic Optimization Model

Phase 7 adds a bounded complete-plan stochastic selector. It is not the full
Action Plan multi-cargo MILP.

For eligible complete candidate plan `i`, the objective is
`sum_s P_s * C_i,s`. Exactly one binary candidate is selected:
`sum_i x_i = 1`, `x_i in {0,1}`. A selected plan is first-stage and is not
allowed to change vessel or mode after observing a scenario.

The implementation enumerates supplied complete plans and their booking
alternatives. It does not generate routes or continuous berth schedules.
Scenario infeasibility is retained and excluded; development-only deadline
policy must be explicit in the result.

<a id="docs-sprint3-technical-architecture-md"></a>

### Technical Architecture

### Sprint 3 Technical Architecture

#### Scope and requirements basis

Design an additive maritime cargo-allocation optimizer using OR-Tools
MPSolver/SCIP, a source-backed physical-constraint layer, the frozen Sprint 2
forecast, and an independent brute-force oracle. The Action Plan defines the
objective, C1-C9 constraints, S1-S10 acceptance logic, B0/B1 baselines, and
15-day gates. See [REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md).

The Action Plan PDF is draft v1.0 and requests primary-source verification
for `[Verify]` values. Phase 2.5 aligned requirements and recorded research
inputs. Phase 3 added typed domain records, read-only TOML reference loading,
simplified vessel-intake calculations, and deterministic physical feasibility
screening. Phase 4 added a bounded direct-shipping deterministic selector and
independent exhaustive checker. Phase 5 adds explicit tide-slot timing and
waiting/demurrage evaluation, lighterage and two-leg transshipment candidate
evaluation, complete-plan selection, and independent exhaustive verification.
All new maritime examples remain synthetic development evidence. No
operational source data is ingested, S1-S10 are not run, and Sprint 1/2
behavior is preserved.

#### Proposed runtime flow

```text
Validated cargo + as-of request
  -> validate WMT/DMT, moisture basis, laycan and exact forecast tuple
  -> read-only, provenance-qualified snapshot of route/vessel/berth/tide/cost
  -> build physically eligible vessel/port/berth/mode/slot options
  -> frozen ForecastInference Q10/Q50/Q90 at supported 30/60-day horizons
  -> explicit freight/congestion scenario policy and complete joint weights
  -> OR-Tools MPSolver / SCIP MILP
  -> independent small-instance brute-force oracle + feasibility re-check
  -> explainable versioned JSON, cost/provenance, binding constraints,
     runner-up and cost gap
  -> persist run snapshot and results only after approved migration
```

Missing physical inputs, unsupported forecasts, missing tariffs, incomplete
scenario probabilities, unknown dependence, invalid unit conversion, an
infeasible model or solver failure must return explicit status and diagnostics.
Do not silently remove a hard constraint, select an unverified default, or
return a success-shaped zero cost.

#### Model and policy boundaries

- **Solver:** `pywraplp` with SCIP, as selected in Action Plan §1.3. Keep the
  optimizer optional so forecast/ingestion paths do not import it unnecessarily.
- **Vessel/port:** sourced usable capacity, actual draft/LOA/beam and berth
  compatibility; DWT or typical class ranges alone are insufficient.
- **Tide/transfer:** date-specific allowable draft and windows; service-backed
  lighterage/transshipment with capacities, throughput, loss, delay and cost.
- **Objective:** the full model includes ocean freight,
  lighterage/bunkering, voyage/port/handling, waiting and expected demurrage,
  normalized to an approved currency and unit. Phase 4 implements only
  explicit deterministic direct charges for the one-cargo selector.
- **Forecast:** reuse `ForecastInference`; exact trained tuples only, horizons
  30/60, `USD/DMT`, synthetic labels and existing digests/provenance. No model
  training or modification. Capesize-Haldia remains unsupported.
- **Scenario weights:** the Action Plan specifies Q10/Q50/Q90 weights
  `0.3/0.4/0.3` (sum 1.0) as a discrete approximation. These are not inferred
  from quantile labels and do not establish the model's statistical mean.
  Congestion weights are incomplete; freight/congestion dependence is
  unspecified. Do not construct joint probabilities until approved.
- **Oracle:** enumerate bounded options independently of MILP helpers and
  independently recompute objective/physical feasibility.
- **Explainability:** chosen plan, full cost breakdown, forecasts, hard
  exclusions, binding constraints, runner-up/cost gap, assumptions, source
  tags and frozen-model/solver identities.

The linear draft/intake approximation and deterministic/stochastic details
are specified in [MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md).
The ten source-defined business outcomes are in `sprint3/config/acceptance_scenarios.toml`;
numeric fixtures remain incomplete and all are `not_run`.

#### Components and contracts

| Component / file | Purpose; inputs -> outputs | Dependencies | Acceptance criteria | Testing strategy |
|---|---|---|---|---|
| Domain/config: `sprint3/optimization/cargo_request/schemas.py`, `sprint3/optimization/reference_data/config.py`, `sprint3/config/*.toml` | Typed status/units/provenance; TOML evidence -> validated configuration or explicit error. | Python stdlib `tomllib`; existing types. | Reject template-only/empty runtime inputs; retain source, status, units, missing fields; do not treat research values as verified. | Parse all seven TOML files, validate required metadata, test missing fields/status failures and scenario weights. |
| Vessel intake: `sprint3/optimization/physical_feasibility/vessel_intake.py` | Vessel condition/draft, capacity and data provenance -> supported intake or typed rejection. | Standard library; later source-backed vessel records. | No class defaults; enforce capacity and a single replaceable intake interface. | Hand-calculated boundaries and missing hydrostatics; compare supported method against independent calculation. |
| Read-only data: `sprint3/optimization/reference_data/data_loader.py` | As-of request -> source-qualified vessel, berth, tide, lane, cost and transfer snapshot. | Existing `ports`, `berths`, `trade_lanes`, `data_sources`; psycopg. | Stable read-only snapshot; stale/partial/unverified mandatory data is surfaced and blocks. | Mocked repository tests, disposable DB migration/integration checks, transaction/read-only assertions. |
| Forecast adapter: `sprint3/optimization/freight_forecasting/forecast_adapter.py` | Supported point-in-time tuple -> frozen Q10/Q50/Q90 envelope. | `ForecastInference`, `freight_data.py`, `freight_features.py`. | Exact trained route/class/commodity and 30/60 horizon only; retain synthetic target/proxy label, `USD/DMT`, model/calibration/feature digest. Reject Capesize-Haldia. | Existing `FreightForcasting.verify_capesize`; adapter tests for unsupported tuples, horizon, provenance and future-feature rejection. |
| Physical constraints: `sprint3/optimization/physical_feasibility/constraints.py`, `sprint3/optimization/transportation_alternatives/tide_optimizer.py` | Candidate vessel/berth/slot/mode -> eligibility, wait and explicit reasons. | Source-backed vessel, port, tide and service records. | Enforce capacity, draft, LOA, beam, commodity, laycan and transfer constraints; never relax missing limits. | Every constraint can bind; property tests; independent feasibility checker. |
| Cost/stochastic layer: `sprint3/optimization/cost_and_uncertainty/cost_calculator.py`, `sprint3/optimization/cost_and_uncertainty/scenario_generator.py`, `sprint3/optimization/optimization/stochastic_solver.py` | Direct cost breakdown is implemented; weighted scenario costs remain future. | Standard library; future forecast adapter and approved joint weights. | Direct charges require explicit rate units, moisture for conversion, explicit inclusion of bunker/hire; stochastic costs require approved complete joint policy. | Hand-calculated direct cost and missing-vs-zero tests; future weight/dependence tests. |
| Transfer options: migration `transfer_options`; later loader/model | Lighterage/transshipment path, capacity, throughput, loss, delay and costs. | Existing canonical ports/berths and `data_sources`; approved tariffs. | Do not invent Dhamra/Sandheads operational data; transfer mode is eligible only with complete provenance and capacity/cost. | FK/check tests on disposable DB; validation of missing capacity/cost and mode/location. |
| Deterministic direct selector: `sprint3/optimization/optimization/solver.py` | Typed one-cargo direct candidates -> minimum explicit direct cost or structured blocked/infeasible result. | OR-Tools 9.15.6755 / SCIP; existing physical constraint layer. | Revalidate physical feasibility; one binary per eligible candidate; exactly one selected; preserve rejection reasons and status. | Known-cost and tie tests, synthetic rejected candidates, status/error paths, and fixed-seed bounded cases. |
| Oracle: `sprint3/optimization/independent_verification/oracle.py` | Small direct instance -> independently recomputed physical and cost results. | Python stdlib; shared typed records only. | Do not call Phase 3 constraints or direct-cost implementation; compare feasible set, objective and selected optimum. | Hand-authored cases, forged-feasibility test and fixed-seed candidates. |
| Baselines: future `sprint3/validation/baselines.py` | Same as-of/cost inputs -> B0/B1 and optimized comparison. | Solver, frozen baseline definitions and replay data. | Freeze definitions by Day 10; report required metrics and synthetic label; no unsupported 10-15% claim. | Identical cases/costs, regression of B0/B1 rule behavior, replay summaries. |
| Explain/API: `sprint3/optimization/final_recommendation/explainer.py`, `sprint3/optimization/final_recommendation/api_contract.py` | Run, cost, forecast and provenance -> stable versioned JSON. | Domain result models. | Include status, options/reasons, units, source tags, binding constraints and runner-up gap; no secrets or fake values. | Schema and deterministic serialization tests; unsupported/blocked outputs. |
| Database: `Data Collection/04_Database/sql/004_sprint3_optimization.sql` | Add vessel/port/tide/cost/transfer/scenario/forecast/run/result persistence. | PostgreSQL/TimescaleDB; canonical Sprint 1 tables. | Additive, provenance-aware, no copied port/berth/lane masters or seeded production values. | Complete 001 + route/berth seed + 003 sequence on a new disposable database; execute 004 twice; constraints/FKs and no seed rows. |
| Acceptance runner: `sprint3/tests/`, future `sprint3/validation/` | Execute S1-S10 and oracle/property checks; retain evidence. | pytest, SCIP, approved fixture data. | All ten pass, compare with oracle, one-command replay; no case is considered passed before execution. | Focused tests then full Sprint 3 suite; report actual results/status. |

#### Schema and versioning

The repository migrations 001-003 exist; the next local migration is
`004_sprint3_optimization.sql`. The Action Plan calls its new file
`005_sprint3_schema.sql` (§6.2, p. 7), which conflicts with the actual
repository numbering. Keep the local sequence at 004 unless the repository
owners identify an omitted migration. Revised 004 remains provisional.

The new migration references canonical `data_sources`, `ports`, `berths` and
`trade_lanes`. It adds transfer service records because the original nine
tables lacked a typed way to capture lighterage/transshipment capacity,
location, delay, loss and scoped cost. Acceptance records can have no
probability; stochastic scenario weights are validated as complete sets by
application logic. Port/berth consistency and joint scenario-weight sums also
require application validation.

#### Acceptance, baseline and runtime JSON

Action Plan §9 (pp. 11-12) defines S1-S10. Each configuration record includes
source-defined behavior, explicit unspecified fields and `execution_status =
"not_run"`. Do not replace missing values with fabricated fixtures. Before
solver acceptance, complete each scenario from approved, source-backed values.

B0 and B1 are defined in Action Plan §10.1 (p. 12); freeze baseline rules
before examining solver results. Use the same synthetic as-of dates and
S1-S10 cases, report mean/median cost per tonne, total cost, demurrage,
share-cheaper and spread. Label all results `indicative - synthetic freight
data`; real-data replay is not available.

The JSON response is intended to include:

- contract version, run ID and explicit status (`optimal`, `feasible_limit`,
  `infeasible`, `unsupported`, `blocked_data`, `invalid_request` or
  `solver_unavailable`);
- selected cargo/vessel/port/berth/slot/mode and booking offset, if feasible;
- original/normalized cargo quantity and units, forecast quantiles and
  synthetic labels, cost breakdown/currency/basis and scenario weights;
- binding constraints, excluded alternatives/reasons and runner-up cost gap;
- source references/tags/effective dates, data snapshot, model/calibration,
  solver and Git identities.

This is a future contract only; no Sprint 4 dashboard/API is implemented.

#### Phase 3 implementation boundary

- `optimization.schemas` defines typed cargo, vessel, port/berth, tide,
  transfer, cost, congestion, request and feasibility result models. Partial
  reference records can be preserved for gap reporting, but explicit
  completeness methods and feasibility checks fail closed.
- `optimization.vessel_intake` computes remaining capacity, the Action Plan's
  linear draft approximation, intake shortfall and moisture-based WMT/DMT
  conversion. It never treats DWT as usable cargo capacity.
- `optimization.constraints` enumerates direct vessel/port/berth/tide
  candidates with structured physical checks and source/date diagnostics. It
  does not pick an optimal plan or infer a transfer service.
- `optimization.config` and `optimization.data_loader` load the existing TOML
  references without writing to the verified database. Synthetic test data is
  isolated under `sprint3/tests/fixtures/`; operational mode requires verified,
  effective-dated records.
- The Phase 3 data loader is TOML-backed. A DB-backed as-of repository adapter
  remains future work; migration 004 is still not applied to the verified DB.
- `sprint3.validation.feasibility_demo` demonstrates the evaluator using only
  synthetic fixtures and does not call the frozen forecast or cost layer.

The Phase 3 evaluator treats date-matched tide windows as candidate inputs.
Phase 4's direct selector remains a direct-only implementation. Phase 5
evaluates explicit tide windows and complete transfer alternatives but does
not derive sailing ETA, optimize booking offsets, or search for routes and
services. Restricted-draft direct calls are rejected with estimated
shortfall; the result does not imply that a real lighterage service is
available.

#### Phase 4 deterministic implementation boundary

- `optimization.cost_calculator` computes a provenance-bearing direct cost
  breakdown from explicit freight, port, handling, waiting, demurrage and
  optional direct charges. It provides no production rates.
- `optimization.solver` rebuilds physical feasibility for every candidate,
  checks reference eligibility for the selected mode, recalculates costs and
  creates one SCIP binary per eligible option with a single exactly-one
  constraint. Missing cost data cannot become zero.
- `optimization.oracle` independently recomputes physical rules and cost
  lines, then compares the feasible ID set, objective and selected optimum.
- `sprint3.validation.deterministic_demo` emits JSON for a synthetic
  Paradip-only direct choice and requires an oracle match before success.
- The scope excludes split cargo, multiple parcel interactions, stochastic
  forecast/congestion scenarios, booking offset, ETA/laycan, tide-slot
  optimization, lighterage/transshipment, baseline comparison and S1-S10.
- Synthetic data is explicitly tagged and barred from operational validation.

#### Phase 5 tide, transfer and complete-plan boundary

- `optimization.tide_optimizer` evaluates explicit arrival windows and
  source-qualified tide slots; verifies entry, transit, handling and delivery
  deadline; and computes separate explicit waiting and demurrage charges.
  Tide height is not treated as allowable draft, and UKC semantics must be
  explicit.
- `optimization.transfer_optimizer` evaluates one explicit lighterage
  operation or a two-leg, one-hub transshipment plan. It enforces service
  route/availability/effective date, capacity, throughput, commodity, cargo
  conservation/loss, timing, tide requirements and complete cost data.
- `optimization.solver.solve_transportation_candidates` selects one
  precomputed complete direct/lighterage/transshipment candidate. It does
  not create voyage, route, port, time-slot, transfer or cargo-allocation
  variables and is not the full Action Plan MILP.
- `optimization.oracle.enumerate_transportation_plans` independently
  re-evaluates the bounded candidate set, physical constraints, tide timing,
  transfer schedule, cargo conservation and costs before comparing the SCIP
  result.
- Synthetic evidence is in `sprint3/tests/transfer_fixtures.py` and
  `sprint3/validation/transfer_optimization_demo.py`; the demo does not
  access the verified database or frozen forecasts.
- Forecast quantiles, stochastic congestion, joint weights, booking choice,
  route-derived ETA/laycan, B0/B1 baselines, and official S1-S10 acceptance
  remain outside scope or unrun.

#### Phase 6 frozen-forecast integration boundary

- `optimization.forecast_adapter` explicitly loads the frozen
  Capesize-inclusive bundle once and supports explicit database or
  checksummed-CSV observation sources. It uses existing `predict_history`
  point-in-time feature construction.
- `optimization.schemas.ForecastDistribution` preserves raw and calibrated
  quantiles, dates, horizon, model/calibration provenance, observation source
  and validation status.
- `optimization.cost_calculator` uses Q50 USD/DMT, converting WMT to DMT only
  with explicit moisture. It preserves all non-freight and leg/transfer cost
  components and exposes Q10/Q50/Q90 illustrative cost scenarios.
- Direct and multi-leg candidate preparation can replace only the freight
  charge with an exact supported forecast charge. Unsupported legs are
  rejected or require a separate provenance-labelled rate; there is no
  automatic vessel/route/commodity substitution.
- `optimization.oracle.verify_forecast_cost_arithmetic` independently
  recalculates DMT cargo, freight arithmetic and non-freight totals. It does
  not independently validate LightGBM statistical accuracy or calibration.
- `sprint3.validation.forecast_optimization_demo` demonstrates a 2025-09-01
  historical, synthetic forecast-informed direct selection. It is not a
  current market recommendation.
- Quantile weights, congestion, stochastic optimization, CVaR, booking
  timing and Sprint 4 work remain outside Phase 6.

#### Current blockers and next phase

1. Draft Action Plan's approval and stale Sprint 2 dependency statements need
   owner confirmation.
2. No complete vessel hydrostatics/usable capacity, current allowable draft,
   tide schedule, berth beam limits, Dhamra berth, transfer service, or
   port-specific commercial tariffs are available.
3. Congestion distributions are incomplete and freight/congestion dependence
   is unspecified.
4. Most S1-S10 input values are absent; cases have not been executed.
5. Baseline replay cannot claim real savings on synthetic target data.

Phases 4-5 pass synthetic deterministic implementation tests only.
Operational optimization remains blocked until the Action Plan is approved
and current vessel particulars, allowable port/berth limits, tide slots,
commodity permissions, transfer services and commercial tariffs are verified
and effective-dated. No official acceptance scenario, commercial saving or
operational recommendation is claimed. See
[EXTENDED_MILP_FORMULATION.md](#docs-sprint3-extended-milp-formulation-md) and the Phase 5
model documents for implemented boundaries.

#### Phase 7 boundary

The stochastic layer evaluates bounded supplied complete plans and booking
alternatives. It preserves the existing deterministic, tide and transfer
layers and adds weighted scenario costs, expected risk metrics and one
binary variable per complete candidate. It does not create a full multi-cargo
MILP, continuous schedule or recourse policy. Synthetic demonstrations and
tests are the only evidence added in this phase.

#### Phase 7.5 audit

The stochastic candidate validator now rejects forged cost arithmetic and
positive-probability infeasible scenarios. Booking offsets propagate schedule
dates and horizons. Supplied joint distributions are checked against freight
and congestion marginals. Candidate completeness remains bounded by supplied
complete plans.

#### Phase 8 synthetic acceptance

The acceptance runner loads isolated S1-S10 fixtures, executes representable
synthetic checks, and emits JSON/CSV/Markdown reports. S2 remains blocked.
No official operational scenario is executed or marked formal PASS.

<a id="docs-sprint3-tidal-optimization-model-md"></a>

### Tidal Optimization Model

### Sprint 3 Tide and Waiting Model

#### Scope

`sprint3/optimization/transportation_alternatives/tide_optimizer.py` evaluates explicitly supplied, effective
tide-slot candidates. It computes a time-feasible entry, transit, handling,
waiting and delivery outcome, then checks vessel/port physical feasibility
against the slot's usable draft limit. It does not predict tides, create
windows, choose an arrival forecast, or optimize over a continuous schedule.

All timestamps must be timezone-aware and consistent with the named IANA
timezone. A tide record must identify its port, optional berth, source,
verification state, effective date, datum and draft-limit semantics. Tide
height is not vessel allowable draft. Channel depth can be adjusted only for
an explicit under-keel-clearance value; an allowable-draft value that omits
UKC is blocked until an explicit sourced adjustment is available.

#### Schedule calculation

For estimated arrival `A`, slot start `S`, slot end `E`, transit duration
`T`, handling duration `H`, and deadline `D`:

```text
entry     = max(A, S)
transit_end = entry + T
delivery  = transit_end + H
waiting   = max(0, entry - A)
```

A slot is time-feasible only if arrival is within the request's arrival
window, arrival is no later than `E`, `transit_end <= E`, and `delivery <= D`.
The evaluator returns explicit `INFEASIBLE`, `INSUFFICIENT_DATA`, or
`UNSUPPORTED` outcomes rather than relaxing these conditions.

#### Waiting and demurrage cost

Waiting is billed separately from demurrage. If waiting counts toward laytime:

```text
counted_hours = prior_counted_hours + waiting_hours
demurrage_days = max(0, counted_hours - laytime_hours) / 24
waiting_days = waiting_hours / 24
```

An explicit waiting charge is required when waiting is positive; an explicit
demurrage tariff and contract rule are required when demurrage is positive.
Both rates must use the requested currency per day and preserve provenance.
Missing laytime, prior counted time, the waiting-count policy, or a required
rate blocks the cost breakdown. A zero charge is not inferred from missing
data.

#### Transfer integration

Each shipping leg at a tide-restricted endpoint must include a matching
evaluated waiting decision for the same vessel, port and slot. The decision's
estimated arrival must exactly match the leg's explicit arrival timestamp.
The complete-plan solver checks the selected plan's status and costs; the
independent oracle recalculates slot entry, transit, delivery, waiting and
waiting/demurrage charges from the stored input fields.

Lighterage evaluates a mother-vessel intake at the most restrictive
source-backed draft limit. It requires a distinct explicit onward lighter
cargo leg and evaluates each leg's required tide conditions. Transshipment
requires two connected legs and a hub transfer service; the second leg may
not depart until first-leg arrival, unloading, transfer, storage and
reloading have elapsed. See [LIGHTERAGE_MODEL.md](#docs-sprint3-lighterage-model-md) and
[TRANSSHIPMENT_MODEL.md](#docs-sprint3-transshipment-model-md).

#### Limitations and evidence

This is a deterministic schedule evaluator, not a tide forecast, navigational
clearance system, or certified marine operating calculation. It assumes
provided transit/handling durations and a single selected window. It does not
derive ETA from route distance, optimize berth occupancy or model weather,
currents, pilotage, tidal prediction uncertainty, or concurrent vessel
traffic. The 7.8 m Haldia example and all current slots/rates are isolated
synthetic test inputs. No operational tide or cost record is asserted.

Focused tests cover waiting, spring/neap-style slots, timezone consistency,
window fit, deadline, draft/UKC semantics, missing contract terms and
independent schedule/cost checks. Official S1-S10 acceptance remains unrun.

<a id="docs-sprint3-transshipment-model-md"></a>

### Transshipment Model

### Sprint 3 Transshipment Model

#### Scope

`sprint3/optimization/transportation_alternatives/transfer_optimizer.py::evaluate_transshipment` evaluates one
explicit two-leg route through one declared intermediate port. It is not a
route finder or fleet scheduler. Exactly two shipping legs are supported;
additional voyages, multiple hubs, cargo splitting and implicit rerouting are
unsupported.

#### Route, quantity and time requirements

The first leg must connect the requested origin to the intermediate port;
the second must connect that port to the requested destination. A
source-qualified transshipment service must identify the same origin, hub and
destination. Both explicit leg quantities must equal the complete cargo
quantity in a compatible weight basis.

The service must be available, effective, commodity-compatible, and include
capacity, throughput, delay, loss and required cost data. Transfer duration is
calculated as:

```text
transfer_hours = service_delay_hours
               + cargo_WMT / throughput_WMT_per_day * 24
```

The second departure must be no earlier than:

```text
first_arrival
+ first_leg_unloading
+ transfer_hours
+ explicit_storage_hours
+ second_leg_loading
```

Each endpoint is independently checked for physical constraints and its
required tide-window decision. The independent oracle repeats route,
capacity, timing, cargo conservation, tide and cost checks rather than
trusting the evaluator's feasibility status.

#### Costs and cargo loss

The cost breakdown combines both leg costs, required tide waiting/demurrage,
service transfer costs and explicit storage costs. Positive transfer duration
requires a transfer/handling rate; positive storage duration requires a
storage rate. Costs retain scope, unit, currency and provenance. Any transfer
loss that prevents delivery of the full requested amount makes the plan
infeasible.

#### Limitations

The implementation does not model port terminal handling capacity,
containerized or multi-stage handling, transfer cargo inventory states,
capacity batching, barge/vessel interactions beyond declared constraints,
weather or operational queues. All current test services, routes, port
identities and prices are synthetic; no Dhamra berth or commercial
transshipment service is established. Official S1-S10 acceptance remains
unrun.

<a id="docs-sprint3-unit-conversion-rules-md"></a>

### Unit Conversion Rules

### Sprint 3 Unit Conversion Rules

#### Weight bases

- `WMT`: wet metric tonnes, the physical cargo mass used by the current vessel
  capacity and draft approximation.
- `DMT`: dry metric tonnes, the rate basis used by the frozen Sprint 2 forecast
  (`USD/DMT`).
- Cargo request quantity must be positive and declare exactly one supported
  basis. No unit or basis is inferred from a number.

Let `M` be measured moisture in percent by wet mass. Only when `0 <= M < 100`
and the measurement/source basis is available may the implementation convert:

```text
DMT = WMT * (1 - M/100)
WMT = DMT / (1 - M/100)
```

The runtime helper requires a moisture value for a WMT↔DMT conversion; missing,
negative, non-finite or 100% moisture is rejected. Same-basis conversion does
not require moisture. The quantity is not rounded by this layer.

#### Applying units

- Vessel usable cargo capacity, loaded quantity, draft-limited intake and
  lighterage shortfall are WMT in this phase.
- Freight forecast rates remain `USD/DMT`. A future forecast-cost calculation
  must first obtain DMT using measured moisture; this phase does not calculate
  freight cost.
- Vessel DWT is a distinct tonnes-DWT measure. It is not cargo capacity.
- LOA, beam, draft and tide height use metres; speed uses knots; congestion and
  transfer delay use days.
- Monetary inputs must have an explicit currency and unit basis. No currency
  conversion is implemented or assumed.

#### Provenance and precision

Keep the original quantity, original basis, moisture percent, moisture source,
converted quantity and conversion rule together in future solver/API
explanations. No moisture data is present in the approved operational sources;
the demonstration's 8% value is explicitly synthetic. Do not convert a WMT
scenario into DMT, or claim a forecast-cost result, without measured moisture
evidence.

<a id="docs-sprint3-vessel-constraint-model-md"></a>

### Vessel Constraint Model

### Sprint 3 Vessel Constraint Model

#### Scope and evidence boundary

`sprint3/optimization/cargo_request/schemas.py`, `sprint3/optimization/physical_feasibility/vessel_intake.py`, and
`sprint3/optimization/physical_feasibility/constraints.py` provide typed vessel particulars and deterministic
physical screening. This is not the MILP cost optimizer. The linear draft
approximation follows Action Plan §6.4 (p. 8) and the limitations in
[MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md).

Repository class ranges are review-stage values marked `[Verify]`; they are not
individual vessel particulars. The synthetic vessels in
`sprint3/tests/fixtures/vessel_specs.toml` are isolated test inputs, not
operational records. DWT is not substituted for usable cargo capacity.

#### Inputs and required evidence

`VesselSpec` preserves vessel ID/class, DWT, usable cargo capacity, LOA, beam,
light/laden draft, speed, optional class ranges, source provenance, verification
status, source tag and effective dates. Missing measurements are represented as
missing so the loader can retain source gaps; `require_physical_inputs()` and
candidate evaluation reject missing mandatory fields rather than supplying
defaults.

Operational screening requires verified provenance and effective dates covering
the evaluation date. Development screening accepts verified inputs or records
explicitly tagged `assumed` / `synthetic` / `synthetic_test_only`. Research and
review values are not accepted as synthetic test values.

#### Capacity and draft equations

Usable capacity is the source-backed maximum cargo mass in **wet metric tonnes
(WMT)** at the vessel's stated loaded condition. Remaining capacity is:

```text
available_WMT = usable_capacity_WMT - already_loaded_WMT
```

The Action Plan's simplified linear intake rule is:

```text
Q_allowed = clip(
    Q_max * (D_allowed - D_light) / (D_laden - D_light),
    0,
    Q_max
)
```

The implementation returns an `IntakeEstimate` containing the physical-feasible
flag, maximum WMT, excess WMT and reason. If `D_allowed < D_light`, it returns
physically infeasible and no lighterage shortfall estimate; zero cargo must not
make the vessel appear physically able to call. At the light draft the formula
allows zero cargo. At or above laden draft it is clipped to usable capacity.

For `0 <= Q <= Q_max`, estimated loaded draft is the inverse linear relation:

```text
D_estimated = D_light + (Q / Q_max) * (D_laden - D_light)
```

The estimator rejects capacity extrapolation. These formulas are planning
approximations, not naval-architect calculations; hydrostatics or TPC curves are
preferred evidence for a production decision.

`assess_cargo_at_draft()` reports the amount above the draft-limited intake. It
does not authorize lighterage: a separately sourced transfer service, capacity,
compatibility, delay and cost are required in a later phase.

#### Candidate checks

For each direct vessel/port/berth/tide candidate, the evaluator checks usable
capacity, draft-derived intake, actual vessel DWT against an explicit port DWT
limit when present, LOA, beam, commodity permissions and required berth type.
Margins use `allowed - actual`; equality is feasible. A missing limit or
permission is insufficient data, never an unlimited allowance.

Results carry `FeasibilityStatus`, constraint name, actual/allowed values, unit,
margin, reason and source reference. The candidate layer does not score costs,
pick a cheaper port, forecast freight, or mark S1-S10 accepted.

#### Tests

`sprint3/tests/test_vessel_intake.py` uses hand-calculated full, partial,
draft-limited and excess cargo examples; checks below-light/above-laden limits,
zero/negative/non-finite values, missing capacity and measured moisture
conversion. `test_constraints.py` covers exact-limit equality, vessel/port
dimensions, DWT, cargo permission, missing berth/tide/moisture, unsupported
research records and expired data.

<a id="reports-sprint3-sprint3-closure-report-md"></a>

### Sprint3 Closure Report

### FreightIQ Sprint 3 closure decision

**Core bounded software: PASS. Synthetic development: PASS. Complete synthetic acceptance: PARTIAL. Operational acceptance: BLOCKED, not executed.**

| Area | Final decision | Evidence |
|---|---|---|
| Automated verification | 167 passed, 0 failed or skipped; 160 prior tests retained | [Final regression and failures encountered](#final-regression-report-archive) |
| S1–S10 | 9 fixture-level PASS, S2 BLOCKED; original end-to-end objectives not all exercised | [Execution-depth and business outcome audit](#final-acceptance-report-archive) |
| Formal acceptance | All ten NOT RUN; closure gate blocked | [Missing approvals](#final-blocker-register-archive) |
| Lighterage / Dhamra | Published charges and design dimensions only; no authorized end-to-end quotes or S2 plan | [Lighterage](#docs-sprint3-lighterage-model-md), [Dhamra](#docs-sprint3-data-gap-analysis-md) |
| Vessel, contract and congestion | Reference-data completeness BLOCKED | [Operational completeness](OPERATIONAL_DATA_COMPLETENESS_REPORT.md) |
| Baselines/replay | Deterministic synthetic 10.6619%; bounded scenario-based replay −0.114% realized aggregate; neither is market evidence | [Baseline verification](#final-baseline-verification-archive) |
| Sensitivity | 14 oracle-checked dimensions, with real rebuilt bounded candidates | [Sweep results](#cleanup-and-integrity), [chart](#cleanup-and-integrity), [decision thresholds](#cleanup-and-integrity) |
| Database | Deployment readiness PARTIAL. Disposable schema/import tests pass; verified database unchanged. | [Regression](#final-regression-report-archive), [approval package](#final-blocker-register-archive) |
| Protected assets / Git | Integrity PASS, public Git handover PARTIAL pending license and scope approval; unstaged | [Handover plan](GIT_HANDOVER.md) |

#### Break-even interpretation

Under the [tested complete synthetic alternatives](#cleanup-and-integrity), waiting beats the lighterage and deeper-port multi-leg plans. Equalizing variable tariffs alone would require negative prices (approximately −0.018 USD/WMT for lighterage and −72.91 USD/WMT for transshipment), so no nonnegative tariff break-even exists in these fixtures. The immediate-vs-delayed expected decision is indifferent at about USD 23.04/DMT for the tested booking slice; delay is preferred above it with the same assumptions. These are component-specific comparisons, not published tariffs or thresholds for operational use.

#### Persistence limits

Migration 004 designs ten tables for vessel, port, tide, transfer, cost, congestion, forecast, scenario definitions, run, and result records. It does not establish canonical IDs for existing synthetic plans, represent leg-level relational identities for a full itinerary, or make the current file-based demo a database write path. A run can carry diagnostics, and a candidate result requires real vessel/berth/lane foreign keys. An explicit non-operational run repository stores and retrieves immutable response snapshots in optimization_runs; disposable round-trip, idempotency, conflicting reuse and rollback passed. Canonical leg/result mapping and production retention design remain software tasks; applying the migration is a separate approval gate. Research stays in a separate snapshot-linked schema.

#### External prerequisites and ownership

The [consolidated task register](#cleanup-and-integrity) maps the 21 closure tasks to implementation and evidence, missing inputs, owners and approvals. Data steward and marine/commercial owners must obtain source and license evidence, current vessel and berth particulars, recognized port clocks and signed service/pricing data. Port and carrier teams must freeze duties and constraints for a faithful S2; the mentor must approve fixtures and formal testing. Developers can extend the missing end-to-end synthetic cases and persistence mappings, but cannot supply those external facts. No Sprint 4 work was performed.

In the sensitivity chart, rust bars indicate a changed selection; blue bars show
the same selected candidate after recomputation. A zero change in the winning
cost does not mean the rejected alternatives were unchanged.

## Consolidation register

- [sprint3/docs/ACCEPTANCE_EXECUTION_DEPTH.md](#docs-sprint3-acceptance-execution-depth-md)
- [sprint3/docs/ACCEPTANCE_TEST_METHODOLOGY.md](#docs-sprint3-acceptance-test-methodology-md)
- [sprint3/docs/BASELINE_METHODOLOGY.md](#docs-sprint3-baseline-methodology-md)
- [sprint3/docs/BOOKING_TIME_OPTIMIZATION.md](#docs-sprint3-booking-time-optimization-md)
- [sprint3/docs/CONGESTION_AND_DEMURRAGE_MODEL.md](#docs-sprint3-congestion-and-demurrage-model-md)
- [sprint3/docs/DATABASE_SCHEMA.md](#docs-sprint3-database-schema-md)
- [sprint3/docs/DATA_GAP_ANALYSIS.md](#docs-sprint3-data-gap-analysis-md)
- [sprint3/docs/DETERMINISTIC_MILP.md](#docs-sprint3-deterministic-milp-md)
- [sprint3/docs/DIRECT_COST_MODEL.md](#docs-sprint3-direct-cost-model-md)
- [sprint3/docs/ENVIRONMENT_SETUP.md](#docs-sprint3-environment-setup-md)
- [sprint3/docs/EXPLAINABILITY_MODEL.md](#docs-sprint3-explainability-model-md)
- [sprint3/docs/EXTENDED_MILP_FORMULATION.md](#docs-sprint3-extended-milp-formulation-md)
- [sprint3/docs/FORECAST_ADAPTER_MODEL.md](#docs-sprint3-forecast-adapter-model-md)
- [sprint3/docs/FORECAST_COST_INTEGRATION.md](#docs-sprint3-forecast-cost-integration-md)
- [sprint3/docs/FORECAST_INTEGRATION_CONTRACT.md](#docs-sprint3-forecast-integration-contract-md)
- [sprint3/docs/FORECAST_SUPPORT_MATRIX.md](#docs-sprint3-forecast-support-matrix-md)
- [sprint3/docs/IMPLEMENTATION_CHECKLIST.md](#docs-sprint3-implementation-checklist-md)
- [sprint3/docs/INDEPENDENT_ORACLE.md](#docs-sprint3-independent-oracle-md)
- [sprint3/docs/JOINT_SCENARIO_GENERATION.md](#docs-sprint3-joint-scenario-generation-md)
- [sprint3/docs/LIGHTERAGE_MODEL.md](#docs-sprint3-lighterage-model-md)
- [sprint3/docs/MARKET_REPLAY_METHODOLOGY.md](#docs-sprint3-market-replay-methodology-md)
- [sprint3/docs/MATHEMATICAL_FORMULATION.md](#docs-sprint3-mathematical-formulation-md)
- [sprint3/docs/OPERATIONAL_DATA_VERIFICATION_REGISTER.md](#docs-sprint3-operational-data-verification-register-md)
- [sprint3/docs/PHASE7_TEST_TRACEABILITY.md](#docs-sprint3-phase7-test-traceability-md)
- [sprint3/docs/PORT_FEASIBILITY_MODEL.md](#docs-sprint3-port-feasibility-model-md)
- [sprint3/docs/RECOMMENDATION_RESPONSE_GUIDE.md](#docs-sprint3-recommendation-response-guide-md)
- [sprint3/docs/REFERENCE_DATA_CATALOG.md](#docs-sprint3-reference-data-catalog-md)
- [sprint3/docs/REPOSITORY_AUDIT.md](#docs-sprint3-repository-audit-md)
- [sprint3/docs/REQUIREMENTS_TRACEABILITY.md](#docs-sprint3-requirements-traceability-md)
- [sprint3/docs/RISK_METRICS.md](#docs-sprint3-risk-metrics-md)
- [sprint3/docs/S1_S10_FIXTURE_READINESS.md](#docs-sprint3-s1-s10-fixture-readiness-md)
- [sprint3/docs/SENSITIVITY_ANALYSIS_MODEL.md](#docs-sprint3-sensitivity-analysis-model-md)
- [sprint3/docs/STOCHASTIC_CORRECTNESS_AUDIT.md](#docs-sprint3-stochastic-correctness-audit-md)
- [sprint3/docs/STOCHASTIC_OPTIMIZATION_MODEL.md](#docs-sprint3-stochastic-optimization-model-md)
- [sprint3/docs/TECHNICAL_ARCHITECTURE.md](#docs-sprint3-technical-architecture-md)
- [sprint3/docs/TIDAL_OPTIMIZATION_MODEL.md](#docs-sprint3-tidal-optimization-model-md)
- [sprint3/docs/TRANSSHIPMENT_MODEL.md](#docs-sprint3-transshipment-model-md)
- [sprint3/docs/UNIT_CONVERSION_RULES.md](#docs-sprint3-unit-conversion-rules-md)
- [sprint3/docs/VESSEL_CONSTRAINT_MODEL.md](#docs-sprint3-vessel-constraint-model-md)
- [sprint3/reports/FINAL_VERIFICATION_REPORT.md](#reports-sprint3-final-verification-report-md)
- [sprint3/reports/SPRINT3_CLOSURE_REPORT.md](#reports-sprint3-sprint3-closure-report-md)

<a id="cleanup-and-integrity"></a>

## Cleanup and integrity

Branch: `integration/freightiq-sprint4-ready`. External backup: `/Users/prakashkumargupta/Developer/FreightIQ-Verification/freightiq-cleanup-backup-20261211-230345` (original workspace, staged/unstaged patches, inventory and checksums). Repository allocation before cleanup: 950,344 KiB; after cleanup, before this appendix: 948,116 KiB. Markdown files: 80 → 39. Consolidated 41 documents; removed 215 files including 157 temporary/cache files and 2 obsolete log directories. Preserved 285 protected file checksums byte-for-byte. This includes raw and processed datasets, source code, test files, frozen models, calibration metadata, SQL, notebooks and configuration. No Git staging, commit, merge or push was performed.

### Post-cleanup regression (latest)

The commands below ran in an isolated copy. The isolated database verification command sets its PostgreSQL transaction read-only. New execution logs are in the external backup.

| Check | Exit | Seconds | Result |
|---|---:|---:|---|
| pip | 0 | 0.27 |  |
| pytest | 1 | 14.35 | 3 failed, 174 passed, 3 warnings, 17 errors in 13.86s |
| compile | 0 | 0.12 |  |
| solver | 0 | 1.17 | 9.15.6755 SCIP 10.0.0 [LP solver: SoPlex 8.0.0] 4.7.0 |
| verify_capesize | 1 | 0.44 |  |
| deterministic_demo | 0 | 0.21 |  |
| transfer_optimization_demo | 0 | 0.11 |  |
| forecast_optimization_demo | 0 | 1.28 |  |
| stochastic_optimization_demo | 0 | 1.21 |  |
| baseline_comparison_demo | 0 | 0.1 |  |
| run_acceptance_scenarios | 0 | 6.68 |  |
| explainable_optimization_demo | 0 | 0.4 |  |
| market_replay | 0 | 1.34 |  |
| sensitivity_analysis | 0 | 10.94 |  |
| vessel_dataset_demo | 0 | 0.11 |  |
| demurrage_dataset_demo | 0 | 0.06 |  |

Frozen Capesize model SHA-256: `8983db1f97a323783de41c25e136912e8c2e65641d748af981a5764606cee7c6`; reference match: **True**.

### Retained dependency-sensitive files

- `sprint3/docs/API_CONTRACT.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/EPAM_DEMO_GUIDE.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/RUNBOOK.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/SPRINT4_HANDOVER.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/SPRINT4_INTEGRATION_CONTRACT.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/references/02_Team_Binary_FreightIQ_Review.md` — original reference or essential runbook/integration guide.
- `sprint3/docs/references/FreightIQ_Sprint3_Action_Plan.pdf` — original reference or essential runbook/integration guide.
- `sprint3/reports/DATASET_VALIDATION_RESULTS.json` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/FINAL_REQUIREMENTS_MATRIX.csv` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/closure_acceptance/scenario_acceptance.csv` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/closure_acceptance/scenario_acceptance.json` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/scenario_acceptance.csv` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/scenario_acceptance.json` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/source_manifest.json` — required input, provenance, or requested machine-readable evidence.
- `sprint3/reports/stochastic_recommendation.json` — required input, provenance, or requested machine-readable evidence.
- `verification_output/MAC_SETUP_GUIDE.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/SPRINT1_VERIFICATION.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/SPRINT2_VERIFICATION.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/SPRINT3_READINESS_REPORT.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/candidate_historical_inference.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/candidate_horizon_metrics.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/candidate_test_metrics.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/frozen_interval_metrics.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/frozen_metrics.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/walk_forward_fold_windows.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/walk_forward_mape_summary.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/committed_reference/walk_forward_metrics.csv` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/execution_summary.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/reproducibility_audit.md` — retained conservatively for Sprint 1/2 verification and reproducibility.
- `verification_output/sprint2_diagnostic/sprint3_forecast_contract.md` — retained conservatively for Sprint 1/2 verification and reproducibility.

### Exact removal inventory

- `.pytest_cache/.gitignore`
- `.pytest_cache/CACHEDIR.TAG`
- `.pytest_cache/README.md`
- `.pytest_cache/v/cache/lastfailed`
- `.pytest_cache/v/cache/nodeids`
- `Data Collection/02_Raw_Data/.DS_Store`
- `Data Collection/06_Validation/scripts/__pycache__/validate_db.cpython-312.pyc`
- `Data Collection/06_Validation/scripts/__pycache__/validate_db.cpython-313.pyc`
- `Data Collection/06_Validation/scripts/__pycache__/validate_indices.cpython-312.pyc`
- `Data Collection/06_Validation/scripts/__pycache__/validate_indices.cpython-313.pyc`
- `Data Collection/06_Validation/scripts/__pycache__/validate_sprint3_datasets.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/db_config.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/db_config.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/export_sprint3_staging_sql.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/export_weekly_indices.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/export_weekly_indices.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_brent_market.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_brent_market.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_capesize.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_capesize.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_coal_trade_volumes.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_coal_trade_volumes.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_freight_csv.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_freight_csv.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_route_config.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/ingest_route_config.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/process_demurrage_data.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/__pycache__/process_vessel_data.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/analyze_existing_data.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/analyze_existing_data.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/generate_capesize_data.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/generate_capesize_data.cpython-313.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/validate_capesize_data.cpython-312.pyc`
- `Data Collection/08_Code_and_Handover/scripts/capesize/__pycache__/validate_capesize_data.cpython-313.pyc`
- `FreightForcasting/__pycache__/forecast_inference.cpython-312.pyc`
- `FreightForcasting/__pycache__/forecast_inference.cpython-313.pyc`
- `FreightForcasting/__pycache__/freight_data.cpython-312.pyc`
- `FreightForcasting/__pycache__/freight_data.cpython-313.pyc`
- `FreightForcasting/__pycache__/freight_features.cpython-312.pyc`
- `FreightForcasting/__pycache__/freight_features.cpython-313.pyc`
- `FreightForcasting/__pycache__/verify_capesize.cpython-312.pyc`
- `FreightForcasting/__pycache__/verify_capesize.cpython-313.pyc`
- `sprint3/docs/.DS_Store`
- `sprint3/docs/ACCEPTANCE_EXECUTION_DEPTH.md`
- `sprint3/docs/ACCEPTANCE_TEST_METHODOLOGY.md`
- `sprint3/docs/BASELINE_METHODOLOGY.md`
- `sprint3/docs/BOOKING_TIME_OPTIMIZATION.md`
- `sprint3/docs/CONGESTION_AND_DEMURRAGE_MODEL.md`
- `sprint3/docs/DATABASE_SCHEMA.md`
- `sprint3/docs/DATA_GAP_ANALYSIS.md`
- `sprint3/docs/DETERMINISTIC_MILP.md`
- `sprint3/docs/DIRECT_COST_MODEL.md`
- `sprint3/docs/ENVIRONMENT_SETUP.md`
- `sprint3/docs/EXPLAINABILITY_MODEL.md`
- `sprint3/docs/EXTENDED_MILP_FORMULATION.md`
- `sprint3/docs/FORECAST_ADAPTER_MODEL.md`
- `sprint3/docs/FORECAST_COST_INTEGRATION.md`
- `sprint3/docs/FORECAST_INTEGRATION_CONTRACT.md`
- `sprint3/docs/FORECAST_SUPPORT_MATRIX.md`
- `sprint3/docs/IMPLEMENTATION_CHECKLIST.md`
- `sprint3/docs/INDEPENDENT_ORACLE.md`
- `sprint3/docs/JOINT_SCENARIO_GENERATION.md`
- `sprint3/docs/LIGHTERAGE_MODEL.md`
- `sprint3/docs/MARKET_REPLAY_METHODOLOGY.md`
- `sprint3/docs/MATHEMATICAL_FORMULATION.md`
- `sprint3/docs/OPERATIONAL_DATA_VERIFICATION_REGISTER.md`
- `sprint3/docs/PHASE7_TEST_TRACEABILITY.md`
- `sprint3/docs/PORT_FEASIBILITY_MODEL.md`
- `sprint3/docs/RECOMMENDATION_RESPONSE_GUIDE.md`
- `sprint3/docs/REFERENCE_DATA_CATALOG.md`
- `sprint3/docs/REPOSITORY_AUDIT.md`
- `sprint3/docs/REQUIREMENTS_TRACEABILITY.md`
- `sprint3/docs/RISK_METRICS.md`
- `sprint3/docs/S1_S10_FIXTURE_READINESS.md`
- `sprint3/docs/SENSITIVITY_ANALYSIS_MODEL.md`
- `sprint3/docs/STOCHASTIC_CORRECTNESS_AUDIT.md`
- `sprint3/docs/STOCHASTIC_OPTIMIZATION_MODEL.md`
- `sprint3/docs/TECHNICAL_ARCHITECTURE.md`
- `sprint3/docs/TIDAL_OPTIMIZATION_MODEL.md`
- `sprint3/docs/TRANSSHIPMENT_MODEL.md`
- `sprint3/docs/UNIT_CONVERSION_RULES.md`
- `sprint3/docs/VESSEL_CONSTRAINT_MODEL.md`
- `sprint3/optimization/__pycache__/__init__.cpython-313.pyc`
- `sprint3/optimization/__pycache__/api_contract.cpython-313.pyc`
- `sprint3/optimization/__pycache__/baseline.cpython-313.pyc`
- `sprint3/optimization/__pycache__/config.cpython-313.pyc`
- `sprint3/optimization/__pycache__/constraints.cpython-313.pyc`
- `sprint3/optimization/__pycache__/cost_calculator.cpython-313.pyc`
- `sprint3/optimization/__pycache__/data_loader.cpython-313.pyc`
- `sprint3/optimization/__pycache__/explainer.cpython-313.pyc`
- `sprint3/optimization/__pycache__/forecast_adapter.cpython-313.pyc`
- `sprint3/optimization/__pycache__/oracle.cpython-313.pyc`
- `sprint3/optimization/__pycache__/research_datasets.cpython-313.pyc`
- `sprint3/optimization/__pycache__/run_repository.cpython-313.pyc`
- `sprint3/optimization/__pycache__/scenario_generator.cpython-313.pyc`
- `sprint3/optimization/__pycache__/schemas.cpython-313.pyc`
- `sprint3/optimization/__pycache__/solver.cpython-313.pyc`
- `sprint3/optimization/__pycache__/stochastic_solver.cpython-313.pyc`
- `sprint3/optimization/__pycache__/tide_optimizer.cpython-313.pyc`
- `sprint3/optimization/__pycache__/transfer_optimizer.cpython-313.pyc`
- `sprint3/optimization/__pycache__/vessel_intake.cpython-313.pyc`
- `sprint3/reports/FINAL_VERIFICATION_REPORT.md`
- `sprint3/reports/GIT_RECOMMENDED_FILES.txt`
- `sprint3/reports/PENDING_TASK_REGISTER.csv`
- `sprint3/reports/SPRINT3_CLOSURE_REPORT.md`
- `sprint3/reports/baseline_comparison.csv`
- `sprint3/reports/baseline_comparison.json`
- `sprint3/reports/closure_logs/disposable_database.exit`
- `sprint3/reports/closure_logs/disposable_run_repository.exit`
- `sprint3/reports/closure_logs/initial_status.txt`
- `sprint3/reports/closure_logs/integrity.exit`
- `sprint3/reports/closure_logs/research_staging.exit`
- `sprint3/reports/closure_logs/status.txt`
- `sprint3/reports/closure_transfer_thresholds.json`
- `sprint3/reports/market_replay_results.csv`
- `sprint3/reports/market_replay_results.json`
- `sprint3/reports/regression_logs/status.txt`
- `sprint3/reports/sensitivity_cost_changes.png`
- `sprint3/reports/sensitivity_results.csv`
- `sprint3/reports/sensitivity_results.json`
- `sprint3/tests/__pycache__/deterministic_fixtures.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_acceptance_scenarios.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_acceptance_scenarios.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_api_contract.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_api_contract.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_baseline.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_baseline.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_baseline_comparison.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_baseline_comparison.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_booking_optimizer.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_booking_optimizer.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_closure_booking.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_closure_booking.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_comparison_oracle.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_comparison_oracle.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_config.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_config.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_congestion_model.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_congestion_model.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_constraints.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_constraints.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_data_loader.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_data_loader.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_deterministic_costs.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_deterministic_costs.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_deterministic_solver.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_deterministic_solver.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_explainer.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_explainer.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_feasibility.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_feasibility.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_forecast_adapter.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_forecast_adapter.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_forecast_contract.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_forecast_contract.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_forecast_cost_integration.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_forecast_cost_integration.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_forecast_informed_solver.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_forecast_informed_solver.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_forecast_regression.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_forecast_regression.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_imports.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_imports.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_market_replay.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_market_replay.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_migration_sql.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_migration_sql.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_missing_data.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_missing_data.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_phase5_solver_oracle.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_phase5_solver_oracle.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_recommendation_consistency.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_recommendation_consistency.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_recommendation_serialization.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_recommendation_serialization.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_research_datasets.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_research_datasets.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_scenario_generator.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_scenario_generator.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_schemas.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_schemas.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_sensitivity_analysis.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_sensitivity_analysis.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_solver.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_solver.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_stochastic_costs.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_stochastic_costs.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_stochastic_demo_response.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_stochastic_demo_response.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_stochastic_oracle.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_stochastic_oracle.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_stochastic_solver.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_stochastic_solver.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_tide_optimizer.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_tide_optimizer.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_transfer_optimizer.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_transfer_optimizer.cpython-313.pyc`
- `sprint3/tests/__pycache__/test_vessel_intake.cpython-313-pytest-9.2.0.pyc`
- `sprint3/tests/__pycache__/test_vessel_intake.cpython-313.pyc`
- `sprint3/tests/__pycache__/transfer_fixtures.cpython-313.pyc`
- `sprint3/validation/__pycache__/__init__.cpython-313.pyc`
- `sprint3/validation/__pycache__/baseline_comparison_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/closure_transfer_cases.cpython-313.pyc`
- `sprint3/validation/__pycache__/demurrage_dataset_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/deterministic_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/explainable_optimization_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/feasibility_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/forecast_optimization_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/market_replay.cpython-313.pyc`
- `sprint3/validation/__pycache__/port_reference_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/run_acceptance_scenarios.cpython-313.pyc`
- `sprint3/validation/__pycache__/sensitivity_analysis.cpython-313.pyc`
- `sprint3/validation/__pycache__/stochastic_optimization_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/transfer_optimization_demo.cpython-313.pyc`
- `sprint3/validation/__pycache__/vessel_dataset_demo.cpython-313.pyc`

### Verification retries and final status

- **Frozen forecast verification: PASS on retry.** The first run could not connect because the existing verification container was stopped. After starting that container, the read-only check exited 0: eight foreign-key constraints, 24 expanded predictions, 480 legacy predictions, and CSV/database parity for values, targets, chronological splits and point-in-time features.
- **Sprint 3 dataset validator: PASS.** It reprocessed the isolated copy without touching the repository inputs: 68,337 vessel rows, 11,727 retained, 174 quarantined; 2,500 demurrage rows and zero rejected.
- **Regression is not green.** The 3 failures and 17 setup errors reproduce the pre-cleanup published-forecast issues: the sealed research ledger and isolated projection target are unavailable. No failures were masked and no test expectations were changed.
- **Operational acceptance remains blocked.** S2 lacks a verified Dhamra route and onward quote; source-backed berth, vessel and charter inputs, deployment approvals and mentor sign-off are still outstanding.
