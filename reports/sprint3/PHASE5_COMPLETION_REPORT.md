# FreightIQ Sprint 3 Phase 5 Completion Report

## Summary

Phase 5 adds deterministic tide-window timing and cost evaluation,
single-operation lighterage and two-leg transshipment alternatives, complete
plan selection with SCIP, and an independent exhaustive verifier. It builds
on the Phase 4 direct selector and preserves that interface.

All Phase 5 examples and fixtures are synthetic development evidence. No
operational maritime data was fabricated, no forecasts or stochastic
optimization were integrated, no migration was applied, and Sprint 4 work
was not performed. The draft Action Plan remains unapproved and official
acceptance scenarios S1-S10 remain unexecuted.

## Acceptance criteria

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Explicit tide-slot timing | PASS | Arrival window, entry, transit fit, handling, waiting and delivery deadline are checked by `optimization/tide_optimizer.py`. |
| Tide draft semantics and physical feasibility | PASS | Tide height cannot substitute for allowable draft; datum, UKC semantics, source status and physical feasibility are required. |
| Waiting and demurrage cost | PASS | Separate day-based lines require explicit rates, laytime, counted time and waiting-count policy; missing terms block cost. |
| Lighterage alternative | PASS | One complete mother-vessel plus onward lighter leg is checked for draft-limited intake, service data, capacity, commodity, transfer duration, loss, tide requirements and cost. |
| Transshipment alternative | PASS | Exactly two connected legs, explicit hub/service, capacity, duration, loss, storage and cost are required; onward departure timing is checked. |
| Direct and transfer plan selection | PASS | SCIP selects one complete eligible supplied plan via binary variables and an exactly-one constraint; stable tie handling and diagnostics are preserved. |
| Independent exhaustive verification | PASS | Oracle independently recalculates physical feasibility, schedule, transfer, cargo conservation and costs for the bounded candidate list; verifies selected optimum. |
| Tide ETA tied to leg | PASS | Transfer-plan validation and oracle require the tide decision's estimated arrival timestamp to equal the explicit leg arrival timestamp. |
| Focused Phase 5 suite | PASS | `.venv/bin/python -m pytest -q tests/sprint3/test_tide_optimizer.py tests/sprint3/test_transfer_optimizer.py tests/sprint3/test_phase5_solver_oracle.py`: **38 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Full Sprint 3 suite | PASS | `.venv/bin/python -m pytest -v tests/sprint3`: **96 passed**, 3 OR-Tools SWIG deprecation warnings. |
| Python compilation | PASS | `py_compile` succeeded for optimization modules, Phase 5 demo and focused test/fixture modules. |
| Synthetic transfer demonstration | PASS | JSON CLI returned `OPTIMAL`, selected `synthetic-direct-handymax`, and reported independent oracle verification `true`; three candidates had the synthetic Haldia destination. |
| Phase 4 deterministic direct regression | PASS | `.venv/bin/python -m validation.sprint3.deterministic_demo` emitted a synthetic SCIP plan and oracle-verification result. |
| Dependency consistency | PASS | `.venv/bin/python -m pip check`: `No broken requirements found.` |
| Sprint 2 forecast regression | PASS | `.venv/bin/python -m FreightForcasting.verify_capesize`: validated 8 foreign keys, imported Capesize, verified 24 expanded and 480 legacy predictions, and matched CSV/DB values, targets, chronological splits and point-in-time features. |
| Verified database unchanged by Phase 5 | PASS | No database write or migration command was executed. The forecast verifier was the existing regression command; Phase 5 code does not invoke migration 004. |
| Frozen Sprint 2 models/notebooks unchanged | PASS | No forecast model, notebook, ingestion code or original dependency manifest was edited for Phase 5. |
| Forecast integration and stochastic optimization | NOT RUN | Deliberately outside this phase; no forecast adapter, quantile/congestion objective, joint scenario probability, or statistical expected cost was added. |
| Booking timing, ETA derivation and laycan optimization | NOT RUN | The model uses explicit timestamps; it does not derive voyage ETA from route distance or optimize booking offsets/laycan. |
| Baseline comparison and savings | NOT RUN | B0/B1 are not implemented; no savings claim is made. |
| Official acceptance scenarios S1-S10 | NOT RUN | Draft Action Plan scenario inputs remain incomplete; synthetic tests do not count as official acceptance. |
| Operational readiness | BLOCKED | Verified current tide slots, vessel/berth particulars, transfer services, effective tariffs and approved requirements are not available. |

## Known limitations and risks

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

## Readiness decision

**Phase 5 is complete for synthetic deterministic development. Readiness for
Phase 6 is conditional on review of the implementation, definition of the
next scope, and continued separation of synthetic and operational evidence.
Operational use remains blocked.** No S1-S10 pass, market saving, or real
maritime feasibility is asserted.
