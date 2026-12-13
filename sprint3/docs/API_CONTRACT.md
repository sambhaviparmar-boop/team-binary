# Sprint 3 API Contract

The transport-neutral contract is version
`sprint3-recommendation-v1`. JSON dates are ISO 8601 strings. Optional values
use JSON null, never zero. NaN and Infinity are rejected.

The Python interface is `sprint3.optimization.final_recommendation.api_contract`.
The [request, response and error schemas and examples](../contracts/) are unchanged.

The contract exposes solver status, selected plan, expected cost, cost
components, constraints, alternatives, runner-up, oracle status, provenance,
warnings and operational readiness. It does not expose credentials.
