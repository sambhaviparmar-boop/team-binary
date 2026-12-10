# FreightIQ Sprint 3 closure decision

**Core bounded software: PASS. Synthetic development: PASS. Complete synthetic acceptance: PARTIAL. Operational acceptance: BLOCKED, not executed.**

| Area | Final decision | Evidence |
|---|---|---|
| Automated verification | 167 passed, 0 failed or skipped; 160 prior tests retained | [Final regression and failures encountered](FINAL_REGRESSION_REPORT.md) |
| S1–S10 | 9 fixture-level PASS, S2 BLOCKED; original end-to-end objectives not all exercised | [Execution-depth and business outcome audit](FINAL_ACCEPTANCE_REPORT.md) |
| Formal acceptance | All ten NOT RUN; closure gate blocked | [Missing approvals](PENDING_APPROVALS.md) |
| Lighterage / Dhamra | Published charges and design dimensions only; no authorized end-to-end quotes or S2 plan | [Lighterage](LIGHTERAGE_DATASET_ANALYSIS.md), [Dhamra](DHAMRA_TRANSSHIPMENT_DATA_REPORT.md) |
| Vessel, contract and congestion | Reference-data completeness BLOCKED | [Operational completeness](OPERATIONAL_DATA_COMPLETENESS_REPORT.md) |
| Baselines/replay | Deterministic synthetic 10.6619%; bounded scenario-based replay −0.114% realized aggregate; neither is market evidence | [Baseline verification](FINAL_BASELINE_VERIFICATION.md) |
| Sensitivity | 14 oracle-checked dimensions, with real rebuilt bounded candidates | [Sweep results](sensitivity_results.csv), [chart](sensitivity_cost_changes.png), [decision thresholds](closure_transfer_thresholds.json) |
| Database | Deployment readiness PARTIAL. Disposable schema/import tests pass; verified database unchanged. | [Regression](FINAL_REGRESSION_REPORT.md), [approval package](PENDING_APPROVALS.md) |
| Protected assets / Git | Integrity PASS, public Git handover PARTIAL pending license and scope approval; unstaged | [Handover plan](GIT_HANDOVER.md) |

## Break-even interpretation

Under the [tested complete synthetic alternatives](closure_transfer_thresholds.json), waiting beats the lighterage and deeper-port multi-leg plans. Equalizing variable tariffs alone would require negative prices (approximately −0.018 USD/WMT for lighterage and −72.91 USD/WMT for transshipment), so no nonnegative tariff break-even exists in these fixtures. The immediate-vs-delayed expected decision is indifferent at about USD 23.04/DMT for the tested booking slice; delay is preferred above it with the same assumptions. These are component-specific comparisons, not published tariffs or thresholds for operational use.

## Persistence limits

Migration 004 designs ten tables for vessel, port, tide, transfer, cost, congestion, forecast, scenario definitions, run, and result records. It does not establish canonical IDs for existing synthetic plans, represent leg-level relational identities for a full itinerary, or make the current file-based demo a database write path. A run can carry diagnostics, and a candidate result requires real vessel/berth/lane foreign keys. An explicit non-operational run repository stores and retrieves immutable response snapshots in optimization_runs; disposable round-trip, idempotency, conflicting reuse and rollback passed. Canonical leg/result mapping and production retention design remain software tasks; applying the migration is a separate approval gate. Research stays in a separate snapshot-linked schema.

## External prerequisites and ownership

The [consolidated task register](PENDING_TASK_REGISTER.csv) maps the 21 closure tasks to implementation and evidence, missing inputs, owners and approvals. Data steward and marine/commercial owners must obtain source and license evidence, current vessel and berth particulars, recognized port clocks and signed service/pricing data. Port and carrier teams must freeze duties and constraints for a faithful S2; the mentor must approve fixtures and formal testing. Developers can extend the missing end-to-end synthetic cases and persistence mappings, but cannot supply those external facts. No Sprint 4 work was performed.

In the sensitivity chart, rust bars indicate a changed selection; blue bars show
the same selected candidate after recomputation. A zero change in the winning
cost does not mean the rejected alternatives were unchanged.
