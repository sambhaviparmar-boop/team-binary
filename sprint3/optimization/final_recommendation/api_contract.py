"""Transport-neutral request and response interfaces; no HTTP/Sprint 4 API."""

from dataclasses import dataclass
from datetime import datetime
from datetime import date
import math
import json
from enum import Enum
from typing import Mapping, Protocol, Any

from sprint3.optimization.cargo_request.schemas import OptimizationStatus


@dataclass(frozen=True)
class OptimizationRequest:
    request_id: str
    as_of: datetime
    payload: Mapping[str, object]


@dataclass(frozen=True)
class OptimizationResponse:
    request_id: str
    status: OptimizationStatus
    payload: Mapping[str, object]


class OptimizationHandler(Protocol):
    def handle(self, request: OptimizationRequest) -> OptimizationResponse: ...


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Serialized JSON must not contain NaN or Infinity.")
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    raise ValueError(f"Unsupported JSON value type: {type(value).__name__}")


@dataclass(frozen=True)
class Recommendation:
    recommendation_id: str
    solver_status: str
    selected_plan: Mapping[str, object] | None
    expected_cost: float | None
    currency: str
    cost_breakdown: tuple[Mapping[str, object], ...]
    forecast_distributions: tuple[Mapping[str, object], ...]
    risk_metrics: Mapping[str, object] | None
    constraint_explanations: tuple[Mapping[str, object], ...]
    binding_constraints: tuple[str, ...]
    alternatives: tuple[Mapping[str, object], ...]
    runner_up: Mapping[str, object] | None
    rejected_candidates: tuple[Mapping[str, object], ...]
    baseline_comparisons: tuple[Mapping[str, object], ...]
    oracle_verification: Mapping[str, object] | None
    data_provenance: tuple[Mapping[str, object], ...]
    assumptions: tuple[str, ...]
    warnings: tuple[str, ...]
    operational_ready: bool
    scenario_costs: tuple[Mapping[str, object], ...] = ()


@dataclass(frozen=True)
class RecommendationResponse:
    schema_version: str
    request_id: str
    run_id: str
    generated_at: datetime
    recommendation: Recommendation

    def to_json_compatible(self) -> dict[str, object]:
        payload = {
            "schema_version": self.schema_version,
            "request_id": self.request_id,
            "run_id": self.run_id,
            "generated_at": self.generated_at,
            "solver_status": self.recommendation.solver_status,
            "selected_plan": self.recommendation.selected_plan,
            "expected_cost": self.recommendation.expected_cost,
            "currency": self.recommendation.currency,
            "cost_breakdown": self.recommendation.cost_breakdown,
            "forecast_distributions": self.recommendation.forecast_distributions,
            "risk_metrics": self.recommendation.risk_metrics,
            "constraint_explanations": self.recommendation.constraint_explanations,
            "binding_constraints": self.recommendation.binding_constraints,
            "alternatives": self.recommendation.alternatives,
            "runner_up": self.recommendation.runner_up,
            "rejected_candidates": self.recommendation.rejected_candidates,
            "baseline_comparisons": self.recommendation.baseline_comparisons,
            "oracle_verification": self.recommendation.oracle_verification,
            "data_provenance": self.recommendation.data_provenance,
            "assumptions": self.recommendation.assumptions,
            "warnings": self.recommendation.warnings,
            "operational_ready": self.recommendation.operational_ready,
        }
        if self.recommendation.scenario_costs:
            payload["scenario_costs"] = self.recommendation.scenario_costs
        return _json_safe(payload)

    def to_json(self) -> str:
        return json.dumps(self.to_json_compatible(), indent=2, sort_keys=True)


def build_recommendation_response(
    *,
    request_id: str,
    run_id: str,
    explanation: Mapping[str, object],
    currency: str,
    oracle_verification: Mapping[str, object] | None = None,
    data_classification: str = "synthetic",
) -> RecommendationResponse:
    generated_at = datetime.now().astimezone()
    recommendation = Recommendation(
        recommendation_id=f"{run_id}:recommendation",
        solver_status=str(explanation["solver_status"]),
        selected_plan=explanation["selected_plan"],
        expected_cost=explanation["expected_cost"],
        currency=currency,
        cost_breakdown=tuple(explanation["cost_breakdown"]),
        forecast_distributions=tuple(explanation.get("forecast_distributions", ())),
        risk_metrics=explanation.get("risk_metrics"),
        constraint_explanations=tuple(explanation["constraint_explanations"]),
        binding_constraints=tuple(explanation["binding_constraints"]),
        alternatives=tuple(explanation["alternatives"]),
        runner_up=explanation["runner_up"],
        rejected_candidates=tuple(explanation["rejected_candidates"]),
        baseline_comparisons=(),
        oracle_verification=oracle_verification,
        data_provenance=(
            {"classification": data_classification},
        ),
        assumptions=tuple(explanation["assumptions"]),
        warnings=tuple(explanation["warnings"]),
        operational_ready=False,
        scenario_costs=tuple(explanation.get("scenario_costs", ())),
    )
    return RecommendationResponse(
        schema_version="sprint3-recommendation-v1",
        request_id=request_id,
        run_id=run_id,
        generated_at=generated_at,
        recommendation=recommendation,
    )
