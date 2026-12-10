# FreightIQ Sprint 3 Phase 3 Completion Report

## Summary

Phase 3 adds typed maritime input models, source-aware configuration loading,
vessel intake calculations and preliminary direct-call physical feasibility
evaluation. No cost minimization MILP, transfer selection, stochastic logic or
Sprint 4 functionality was added. No acceptance scenario S1-S10 was run or
marked passed.

All reference values in `tests/sprint3/fixtures/` are explicitly synthetic
test-only values. They demonstrate rule handling, not actual vessel/port
conditions. No Capesize-Haldia forecast was created or inferred.

## Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Verify interpreter and original psycopg dependency | PASS | Project interpreter is Python 3.13.17. `requirements.txt` pins `psycopg[binary]==3.3.6`; the active `.venv` has psycopg and psycopg-binary 3.3.6. `pip check` passes; no dependency was installed or changed. |
| Resolve validator import discrepancy | BLOCKED | Plain direct launch with `.venv/bin/python` reports `No module named 'psycopg'`, while the same interpreter imports the installed package. The direct script succeeds with Python verbose-import mode and through `runpy`; no dependency restoration was needed. The mode-sensitive import discrepancy remains unresolved. |
| Run complete read-only database validator | PASS | Executed the validator with `--read-only --expect-capesize` through the project interpreter using verbose-import mode (and separately through `runpy`); it exited successfully and did not persist validation results. See subcheck results below. |
| Review official requirements and Phase 2.5 evidence | PASS | Action Plan PDF, EPAM review, traceability, formulation, reference catalog, data-gap analysis and prior completion report were reviewed. |
| Add validated typed domain models | PASS | Cargo, vessel, port, berth, tide, handling mode, transfer, cost, congestion, optimization input and feasibility results are defined in `optimization/schemas.py`; units, ranges, provenance and explicit missing-data checks are tested. |
| Implement vessel capacity, draft and WMT/DMT calculations | PASS | `optimization/vessel_intake.py` handles remaining capacity, the documented linear approximation, draft shortfall, below-light infeasibility and moisture-based unit conversion. |
| Implement physical vessel/port feasibility checks | PASS | Candidate checks cover capacity, draft, LOA, beam, applicable DWT, commodity/berth compatibility, source eligibility, dates and required tide windows; results include actual/allowed values, units, margins, provenance and rejection reasons. |
| Add read-only configuration access and validation modes | PASS | Typed TOML loaders preserve provenance and blanks. Development mode accepts explicitly synthetic fixtures; operational mode rejects unverified, incomplete or expired records. No database writes are performed. |
| Create synthetic fixtures for requested vessels and ports | PASS | Four vessel classes, four requested ports and a test-only Haldia tide window are in `tests/sprint3/fixtures/`. Fixtures include relevant capacity, LOA, beam, draft, commodity, tide and missing-data cases. |
| Add and run comprehensive Sprint 3 tests | PASS | `pytest -v tests/sprint3`: **33 passed**, with 3 OR-Tools SWIG deprecation warnings. |
| Run Phase 3 demonstration | PASS | `python -m validation.sprint3.feasibility_demo --as-of 2026-12-05` displayed synthetic cargo, eligible direct candidates, rejected candidates/reasons and permissible intake. |
| Update architecture, checklist and model documentation | PASS | Vessel, port feasibility and unit conversion docs created; architecture/checklist updated. |
| Preserve Sprint 1/2 and defer solver/acceptance work | PASS | Forecast verifier passes; no Sprint 1/2 notebooks or frozen models were changed. No migration was applied to the verified database. Cost optimization, stochastic optimization and S1-S10 remain unimplemented/unrun. |

## Environment and database validation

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

## Implementation boundaries and limitations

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

## Phase 4 readiness

**CONDITIONAL GO for deterministic MILP development on explicitly synthetic,
bounded test inputs only. NO-GO for operational recommendations or claims.**
The solver must consume these fail-closed interfaces and preserve provenance.
Operational runs remain blocked on approved Action Plan status and verified,
effective-dated vessel, berth, allowable-draft, tide, transfer, cost and cargo
data. Phase 3 ends here; the optimization solver is not implemented.
