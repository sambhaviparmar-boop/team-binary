# Sprint 3 Phase 2.5 Completion Report

## Outcome

Requirements alignment, source-qualified reference preparation and final
provisional schema validation are complete. No maritime optimization engine
was implemented. The Action Plan is draft v1.0; approval remains a Gate 0
blocker. See [REQUIREMENTS_TRACEABILITY.md](../../docs/sprint3/REQUIREMENTS_TRACEABILITY.md)
for source and page references and the exact S1-S10 business behaviors.

## Acceptance status

| Criterion | Status | Evidence / limitation |
|---|---|---|
| Official Action Plan and EPAM review readable and requirements transcribed | PASS | Both were read; requirements and source sections/pages recorded in the traceability document. |
| Ten acceptance scenarios represented without invented numerical results | PASS | S1-S10 in `config/sprint3/acceptance_scenarios.toml`; execution status remains `not_run`. |
| Vessel, port, tide, transfer, cost and congestion values source-tagged | PASS | Configuration and [REFERENCE_DATA_CATALOG.md](../../docs/sprint3/REFERENCE_DATA_CATALOG.md) retain source, unit and verification state; unsourced operational values remain missing. |
| Quantile point weights and stochastic policy aligned | PASS | 0.3/0.4/0.3 sums to 1.0. They are a discrete approximation, not an empirical mean; freight/congestion independence is not assumed. |
| Revised additive schema validated on a separate disposable database | PASS | Complete applicable migration sequence was run; revised migration 004 succeeded twice. Ten Sprint 3 tables, 207 constraints across the public schema, and no seed rows were verified. |
| Verified Sprint 1/2 database unaffected | PASS | Read-only check: 21,912 freight observations, 12 scenarios, zero Sprint 3 tables on the verified DB. No migration was run against it. |
| `pip check` | PASS | `No broken requirements found.` |
| `pytest -v tests/sprint3` | PASS | 13 passed; 3 upstream SWIG deprecation warnings. |
| `python -m FreightForcasting.verify_capesize` | PASS | Eight foreign-key checks and Capesize import passed; 24 expanded and 480 legacy predictions matched; CSV/database and target/split/feature checks passed. |
| Full `validate_db.py --read-only` helper | BLOCKED | The project environment lacks `psycopg`; it was not installed. The required read-only DB state was checked directly, and the forecast verifier completed its own DB validations. |
| Operational feasibility or numerical S1-S10 outcomes | NOT RUN | Solver is intentionally out of scope; required vessel, port, tide, transfer, cost and fixture inputs are incomplete. |
| Draft Action Plan approval and migration naming reconciliation | BLOCKED | Action Plan labels itself draft v1.0; it calls its migration 005 while local next sequence number is 004. |

## Migration validation detail

The test database used a separate disposable TimescaleDB and tmpfs data
directory. The applicable Sprint 1 schema, route import, berth seed and
distance-proxy extension ran before migration 004. The migration was applied
twice, confirming additive idempotent table/index creation. The temporary
database was stopped after checks. No verified database volume was deleted,
recreated or migrated.

## Remaining blockers and readiness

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
