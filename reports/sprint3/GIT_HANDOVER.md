# Sprint 3 Git handover proposal

Do not stage, commit, push or merge until the repository owner approves. Git verifies the working tree is on `feature/sprint3-optimization`; broad Sprint 3 additions were untracked before closure work. Review the tracked and untracked inventory in [closure Git status](closure_logs/git_status.log). Inspect regular-file size and licensing before adopting the list below. Do not promote the entire legacy workspace by staging `.`.

## Recommended allowlist

- `.gitignore`, `README.md`, `requirements-sprint3.txt`; `config/sprint3/`, `contracts/sprint3/`, `optimization/*.py`, `validation/sprint3/*.py`, `validation/sprint3/README.md`, and `tests/sprint3/` (tracked source/templates and small synthetic fixtures only).
- `docs/sprint3/*.md`; omit any internal reference PDF or mentor material unless separately cleared for the intended repository.
- `Data Collection/04_Database/sql/004_sprint3_optimization.sql`, `research_staging_proposal.sql` in the same directory, plus workflow scripts `process_vessel_data.py`, `process_demurrage_data.py`, `export_sprint3_staging_sql.py`, `ingest_weekly_indices.sql`, and `validate_sprint3_datasets.py` from their existing handover/validation directories.
- `Data Collection/02_Raw_Data/Sprint3/source_references/README.md`; allow the manually authored `lighterage_costs_reference.csv` and `dhamra_port_reference.csv` under `Data Collection/03_Processed_Data/Sprint3/` only after stewardship review.
- Final Markdown/CSV/JSON reports and validation summaries under `reports/sprint3/` after confirming no private source details; retain command logs locally unless explicitly cleared and required for review.

Exclude both raw snapshots, their row-level derivatives, weekly index CSV changes pending data rights review, `.env*`, credentials/keys, private references, .venv, caches, dump/backup data, scratch files, and unrelated `verification_output/`. Keep original Sprint 1/2 assets unchanged. The dedicated full-data tests require the private source files in the documented local directory and are not self-contained public fixtures.

**Suggested commit:** `feat(sprint3): close synthetic optimization validation and document operational gates`

**Draft PR title:** Sprint 3 optimization, research references, and closure verification

**Draft PR description:** This change completes bounded Sprint 3 optimization verification, explicitly gates external marine references from operational tariffs, and replaces illustrative replay/sensitivity with solver and oracle evidence. It preserves the frozen forecast bundle and historical acceptance fixture. Verified results: 167 passing tests; 9 historical fixture passes and one blocked S2; disposable 001–004 and 771-row community index ingestion checks passed. No verified database changes, operational savings claim, or Sprint 4 implementation are included. Formal closure awaits authenticated operating data, approvals and full scenario execution.

The [exact candidate path list](GIT_RECOMMENDED_FILES.txt) is a review allowlist,
not a staging instruction. It intentionally does not include internal references,
private snapshots, existing notebooks, models, database dumps, or command logs.

The local vessel raw snapshot is about 24 MiB, the demurrage raw snapshot 147 KiB,
and the cleaned vessel output about 5.9 MiB. Their exclusions are about rights,
not size. The verified branch status contains no new staged changes; Python caches,
virtualenv, dumps and local configuration are not in the allowlist.
