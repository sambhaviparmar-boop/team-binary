# Sprint 3 integration boundary

Sprint 4 is a separate presentation and HTTP application. Its browser client must call the Sprint 4 API only; it must not import Sprint 3 Python modules or treat internal implementation details as a browser contract.

## Planned server-side adapter boundaries

- Validate and serialize recommendations through `sprint3.optimization.final_recommendation.api_contract` and the schemas in `sprint3/contracts/`.
- Consume the existing forecast adapter boundaries under `sprint3/optimization/freight_forecasting/`. Preserve the distinction between the active supported 30/60-day outputs and the experimental 1–60-day artifact.
- Invoke the existing optimization interfaces under `sprint3/optimization/optimization/` through a backend service adapter; do not copy algorithms, cost logic, constraints, objectives, scenario logic, or independent verification into Sprint 4.
- Preserve the response's schema version, null semantics, status, cost breakdown, risk fields, alternatives, warnings, provenance, and `operational_ready` value.

## Evidence and readiness boundaries

The Sprint 3 handover and integration contract permit UI/API presentation but do not provide a production HTTP server. They require operational readiness to remain false until source, tariff, and schedule verification is complete. Sprint 4 must not imply live vessel positions, operational berth schedules, verified real-world savings, or operational 1–60-day forecasts. Synthetic and research-only evidence must retain its source classification.

Database initialization is deferred. The configured database target and publication-dependent tests were unavailable in Phase 0; adapters must remain disabled or report unavailable until the intended target is independently verified. No Sprint 4 health response should claim database, model, or optimization health based only on API process availability.

See [Sprint 4 Handover](../../sprint3/docs/SPRINT4_HANDOVER.md) and [Sprint 4 Integration Contract](../../sprint3/docs/SPRINT4_INTEGRATION_CONTRACT.md).
