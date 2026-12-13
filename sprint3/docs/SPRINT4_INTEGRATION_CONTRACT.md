# Proposed Sprint 4 Integration Contract

Sprint 4 may submit optimization requests, receive recommendation responses,
and map response fields to dashboard components:

- Selected plan -> strategy summary
- Cost breakdown -> cost chart
- Constraints -> constraint table
- Alternatives -> candidate comparison
- Runner-up -> runner-up card
- Forecast/risk -> uncertainty panel
- Baseline comparisons -> replay comparison panel
- Warnings/provenance -> evidence and limitation panel

Use `sprint3.optimization.final_recommendation.api_contract` for the Python
interface and [the versioned JSON schemas](../contracts/) for transport-neutral
validation. Existing `optimization.*` imports still resolve to the same
implementation for downstream consumers.

Sprint 3 does not provide a production HTTP server or dashboard. The
[Streamlit reviewer demo](../demo/) is separate from the Sprint 4 application.
