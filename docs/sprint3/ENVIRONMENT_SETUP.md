# Sprint 3 Environment Setup

## Runtime and dependencies

The tested environment is project-local Python 3.13.17 on macOS ARM64. Keep
the existing base requirements intact and install Sprint 3 additions from the
separate manifest:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip install -r requirements-sprint3.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -q tests/sprint3
```

`requirements-sprint3.txt` pins OR-Tools `9.15.6755` and pytest `9.2.0`.
Pre-install binary resolution selected the CPython 3.13 macOS ARM64 OR-Tools
wheel. The OR-Tools release requires `absl-py>=2.0.0`, `immutabledict>=3.0.0`,
`numpy>=2.0.2`, `pandas>=2.0.0`, `protobuf>=6.33.1,<6.34`, and
`typing-extensions>=4.12`. The existing pinned NumPy/Pandas versions met those
requirements; the resolver did not change any package pinned in
`requirements.txt`. `pip check` reported no broken requirements.

TOML is used for config templates because Python 3.13 includes `tomllib`.
PyYAML and Pydantic are not necessary for this initial interface/config scope
and are not added as Sprint 3 dependencies.

## SCIP verification

SCIP is selected explicitly; no backend fallback is allowed. Check it with:

```bash
.venv/bin/python -c 'from ortools.linear_solver import pywraplp; solver = pywraplp.Solver.CreateSolver("SCIP"); assert solver is not None; print(solver.SolverVersion())'
```

Phase 2 observed `SCIP 10.0.0 [LP solver: SoPlex 8.0.0]`. The tests also solve
a small integer model with optimum `x=2`, `y=1`, objective `10`. License
review remains required before production deployment.

## Forecast regression

The database-backed Sprint 2 verifier is read-only. With the verified
TimescaleDB container running and a valid repository-local `.env`, run:

```bash
.venv/bin/python -m FreightForcasting.verify_capesize
```

Do not print, copy, or commit `.env` contents. Phase 2 ran this verifier
successfully: it validated eight foreign-key constraints, one successful
Capesize import, 24 expanded and 480 legacy predictions, and DB/CSV,
supervised-target, chronological-split and point-in-time equivalence.

## Disposable migration test

The verified database is not a migration test target. To test SQL, use a
separate disposable PostgreSQL/TimescaleDB database with no persistent data
volume, apply the existing base schema, then apply `004_sprint3_optimization.sql`.
Bind only to loopback, use no production credentials/data, confirm table and
constraint creation, and remove only the disposable process after testing.
Phase 2 applied the migration twice in such a separate database on port
`55434`; the test DB had no persistent mount and received no input rows.

Do not stop, delete, recreate or alter the verified database volume as part of
dependency or migration checks.
