"""Research-only direct-shipping API contracts."""
from datetime import date, datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo
from pydantic import BaseModel, ConfigDict, Field, AwareDatetime, model_validator

class OptimizationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    source: Literal["postgresql", "research_csv", "rolling_research"]
    planning_timestamp: AwareDatetime
    forecast_origin: date
    horizon_days: Literal[30, 60]
    route_id: Literal["AUS-HYD-PRD"] = "AUS-HYD-PRD"
    commodity: Literal["coking_coal", "thermal_coal"]
    quantity_tonnes: float = Field(gt=0, strict=True)
    weight_basis: Literal["WMT", "DMT"]
    moisture_percent: float | None = Field(default=None, ge=0, lt=100)
    allowed_candidates: list[Literal["Supramax", "Panamax", "Capesize"]] = Field(min_length=1, max_length=3)
    baseline_policy: Literal["B0", "B1"] = "B0"

    @model_validator(mode="after")
    def validate_request(self):
        if self.planning_timestamp > datetime.now(timezone.utc):
            raise ValueError("Future planning timestamps are unavailable")
        if self.planning_timestamp.astimezone(ZoneInfo("Asia/Kolkata")).date() != self.forecast_origin:
            raise ValueError("Planning day must equal forecast origin in Asia/Kolkata")
        if self.weight_basis == "WMT" and self.moisture_percent is None:
            raise ValueError("WMT cargo requires explicit moisture")
        if len(set(self.allowed_candidates)) != len(self.allowed_candidates):
            raise ValueError("Duplicate candidates")
        return self

class OptimizationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classification: Literal["RESEARCH_ONLY_UNAPPROVED_SIMULATION"] = "RESEARCH_ONLY_UNAPPROVED_SIMULATION"
    operational_ready: Literal[False] = False
    mode: Literal["retrospective_research_replay"] = "retrospective_research_replay"
    status: Literal["OPTIMAL", "FEASIBLE", "INFEASIBLE", "NOT_SOLVED", "SOLVER_UNAVAILABLE", "INVALID_INPUT", "INSUFFICIENT_DATA", "UNSUPPORTED"]
    oracle_verified: bool
    selected_candidate: dict | None
    rejected_candidates: list[dict]
    candidate_costs: list[dict]
    solver: dict
    forecast_provenance: dict
    configuration_provenance: dict
    savings: dict
    warnings: list[str]
