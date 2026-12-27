"""Promoted deterministic fixtures. No inference, database access or solver duplication."""
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path

from sprint3.optimization.cargo_request.schemas import (
    CandidateCostInput, CostParameters, DataStatus, Provenance, ValidationMode, WeightBasis,
    DeterministicOptimizationInput,
)
from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
from sprint3.optimization.optimization.solver import prepare_direct_candidate_plans, direct_candidate_id
from sprint3.optimization.physical_feasibility.constraints import evaluate_candidate_feasibility

CONFIG = Path(__file__).resolve().parents[2] / "config/optimization_research/v1"
MANIFEST_SHA = "7bff3c90d3b11b885f4398f21d9a00cb340531f309f396b29a1f4120d1e9f60a"


class ResearchConfiguration:
    def __init__(self, directory=CONFIG):
        directory = Path(directory)
        if hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest() != MANIFEST_SHA:
            raise ValueError("Research manifest integrity failed")
        self.manifest = json.loads((directory / "manifest.json").read_text())
        for name, checksum in self.manifest["files"].items():
            if hashlib.sha256((directory / name).read_bytes()).hexdigest() != checksum:
                raise ValueError("Research configuration integrity failed")
        self.schedule = json.loads((directory / "schedule.json").read_text())
        self.vessels = load_vessel_specs(directory / "vessel_specs.toml")
        self.port = next(p for p in load_port_constraints(directory / "port_berth_constraints.toml")
                         if p.port_name == self.manifest["admitted_port"])
        for vessel in self.vessels:
            if any(getattr(vessel, field) is None for field in (
                "usable_cargo_capacity_tonnes", "loa_m", "beam_m", "light_draft_m", "laden_draft_m")):
                raise ValueError("Incomplete vessel")
        if self.port.max_draft_m is None or self.port.berth is None:
            raise ValueError("Incomplete port")
        if {r["cost_code"] for r in self.schedule["charges"]} != {
            "freight", "port_charge", "handling", "waiting", "demurrage"
        }:
            raise ValueError("Incomplete cost scope")

    def validate_date(self, evaluation_date):
        if not date.fromisoformat(self.schedule["effective_from"]) <= evaluation_date <= date.fromisoformat(self.schedule["effective_to"]):
            raise ValueError("Date outside preserved fixture validity")

    def validate_forecast(self, forecast, evaluation_date):
        self.validate_date(evaluation_date)
        if (forecast.route_id != self.manifest["route_id"] or
            forecast.commodity not in self.manifest["commodities"] or
            forecast.vessel_class not in {v.vessel_class for v in self.vessels} or
            forecast.forecast_origin != evaluation_date or forecast.horizon_days not in (30, 60) or
            forecast.observation_cutoff != evaluation_date - timedelta(days=1) or
            forecast.target_date != evaluation_date + timedelta(days=forecast.horizon_days) or
            not 0 < forecast.q10 <= forecast.q50 <= forecast.q90):
            raise ValueError("Forecast scenario or dates incompatible")

    def cost_input(self):
        s = self.schedule
        provenance = Provenance(s["source_reference"], DataStatus.ASSUMED,
            effective_from=date.fromisoformat(s["effective_from"]),
            effective_to=date.fromisoformat(s["effective_to"]))
        charges = tuple(CostParameters(
            r["cost_code"], r["amount"], r["currency"], r["unit_basis"], provenance,
            "synthetic_test_only", "synthetic",
            quantity_basis=WeightBasis(r["quantity_basis"]) if r["quantity_basis"] else None,
        ) for r in s["charges"])
        return CandidateCostInput(charges, s["waiting_days"], s["demurrage_days"], {})

    def prepare(self, cargo, evaluation_date, allowed_vessels):
        self.validate_date(evaluation_date)
        if cargo.commodity not in self.manifest["commodities"]:
            raise ValueError("Unsupported commodity")
        if not allowed_vessels or not set(allowed_vessels) <= {v.vessel_class for v in self.vessels}:
            raise ValueError("Unsupported candidates")
        vessels = tuple(v for v in self.vessels if v.vessel_class in allowed_vessels)
        checks = evaluate_candidate_feasibility(cargo, vessels, (self.port,),
            evaluation_date=evaluation_date, validation_mode=ValidationMode.DEVELOPMENT)
        plans = prepare_direct_candidate_plans(cargo, vessels, (self.port,),
            {direct_candidate_id(c): self.cost_input() for c in checks},
            evaluation_date=evaluation_date, validation_mode=ValidationMode.DEVELOPMENT)
        return DeterministicOptimizationInput(cargo, plans, evaluation_date, ValidationMode.DEVELOPMENT, "USD")

    @staticmethod
    def baseline_scope():
        # Original B0/B1 omit the complete promoted handling/port/waiting schedule.
        return {"absolute_savings": None, "percentage_savings": None,
                "reason": "Original B0/B1 cost scope differs from the complete promoted direct schedule.",
                "classification": "RESEARCH_ONLY_UNAPPROVED_SIMULATION", "operational_ready": False}
