from datetime import date, timedelta
from decimal import Decimal
from functools import lru_cache
from math import ceil
from os import getenv
from pathlib import Path

from dotenv import dotenv_values
from psycopg import ProgrammingError
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from FreightForcasting.freight_data import CANONICAL_SOURCE, CAPE_SOURCE, expected_scenarios

from sprint3.optimization.cargo_request.schemas import (
    BookingAlternative, BookingOption, CongestionScenario, DataStatus, DependencePolicy,
    ExpectedCostBreakdown, FeasibilityStatus, FreightScenario, MissingRequiredDataError,
    Provenance, ScenarioCostBreakdown, SolverStatus, StochasticCandidatePlan, StochasticOptimizationInput,
    ValidationMode, WeightBasis,
)
from sprint3.optimization.cost_and_uncertainty.cost_calculator import calculate_scenario_demurrage
from sprint3.optimization.cost_and_uncertainty.scenario_generator import (
    generate_joint_scenarios, generate_three_point_freight_scenarios, validate_congestion_scenario_set,
)
from sprint3.optimization.final_recommendation.explainer import explain_stochastic_result
from sprint3.optimization.freight_forecasting.forecast_adapter import (
    ForecastAdapterError,
    ForecastSource,
    FrozenForecastAdapter,
)
from sprint3.optimization.independent_verification.oracle import verify_stochastic_milp_result
from sprint3.optimization.optimization.solver import ScipUnavailableError
from sprint3.optimization.optimization.stochastic_solver import (
    calculate_risk_metrics, solve_stochastic,
)
from sprint3.optimization.physical_feasibility.vessel_intake import convert_quantity_basis
from sprint3.validation.deterministic_demo import EVALUATION_DATE as BOOKING_SCREEN_DATE

# These are the existing Sprint 3 stochastic demo inputs, including its historical route.
BOOKING_FIXTURE = {
    "route_id": "AUS-HYD-PRD",
    "as_of": "2025-09-01",
    "port_id": "synthetic-paradip",
    "vessel_id": "synthetic-panamax",
    "commodity": "coking_coal",
    "quantity_tonnes": 10000,
    "moisture_percent": 8,
}

# Date-level evidence mirrors the authored voyage and aggregate port work from the Sprint 3 booking demo.
BOOKING_VOYAGE_DAYS = 7
BOOKING_PORT_WORK_DAYS = 4
BOOKING_DEFAULT_DELIVERY_DAYS = 80

ROUTE_BY_PORT = {
    "synthetic-paradip": "AUS-HYD-PRD",
    "synthetic-haldia": "AUS-HYD-HLD",
    "synthetic-visakhapatnam": "AUS-HYD-VIZ",
}


BOOKING_DEMO_DATE = date.fromisoformat(BOOKING_FIXTURE["as_of"])
HALDIA_TIDE_END = date(2025, 11, 20)
HALDIA_SYNTHETIC_DRAFT_M = 8.0
FORECAST_DATABASE_ENV = "FREIGHTIQ_FORECAST_DATABASE_URL"
FORECAST_DATABASE_READ_ONLY = "-c default_transaction_read_only=on -c search_path=public -c statement_timeout=10000"
BOOKING_OPTION_IDS = {0: "book-now", 30: "book-30", 60: "book-60"}
BOOKING_ALTERNATIVES = dict(zip(BOOKING_OPTION_IDS, (
    BookingAlternative.NOW, BookingAlternative.AFTER_30_DAYS, BookingAlternative.AFTER_60_DAYS,
), strict=True))
BOOKING_SPOT_ASSUMPTIONS = {
    (route, vessel, commodity): Decimal(rate)
    for route in ("AUS-HYD-PRD", "AUS-HYD-VIZ")
    for vessel, commodity, rate in (
        ("Panamax", "coking_coal", "52"), ("Panamax", "thermal_coal", "52"),
        ("Supramax", "thermal_coal", "55"),
    )
} | {
    ("AUS-HYD-HLD", vessel, "thermal_coal"): Decimal("55")
    for vessel in ("Handymax", "Supramax")
}


def forecast_database_conninfo():
    env_file = Path(__file__).resolve().parents[3] / ".env"
    override = getenv(FORECAST_DATABASE_ENV)
    values = {} if override else dotenv_values(env_file, interpolate=False, encoding="utf-8-sig")
    override = override or values.get(FORECAST_DATABASE_ENV)
    password = values.get("PGPASSWORD") or values.get("POSTGRES_PASSWORD")
    try:
        if override:
            configured = conninfo_to_dict(override)
            if any(not configured.get(field) for field in ("host", "port", "dbname", "user")):
                raise MissingRequiredDataError(("an explicit host, port, database and user in the Dashboard 3 forecast database URL",))
            return make_conninfo(override, options=FORECAST_DATABASE_READ_ONLY)
        if not password and values.get("DATABASE_URL"):
            configured = conninfo_to_dict(values["DATABASE_URL"])
            if configured.get("user") == "freightiq":
                password = configured.get("password")
    except ProgrammingError:
        raise MissingRequiredDataError(("valid Dashboard 3 forecast database connection settings",)) from None
    if not password:
        raise MissingRequiredDataError(("a freightiq password in the repository environment file for the freight forecast database",))

    # The legacy DATABASE_URL can supply the password without changing the local restore endpoint.
    return make_conninfo(
        host="localhost", port=5433, dbname="freightiq_restore", user="freightiq", password=password,
        options=FORECAST_DATABASE_READ_ONLY,
    )


def load_frozen_forecasts():
    conninfo = forecast_database_conninfo()
    try:
        return FrozenForecastAdapter(source=ForecastSource.DATABASE, database_url=conninfo)
    except RuntimeError:
        raise MissingRequiredDataError((
            "access to the freight forecast database. Check the Dashboard 3 connection settings and read permissions",
        )) from None
    except (OSError, ValueError):
        raise MissingRequiredDataError((
            "complete validated freight observations in PostgreSQL and compatible frozen model and calibration files",
        )) from None


@lru_cache(maxsize=1)
def forecast_scenarios():
    port_by_route = {route: port for port, route in ROUTE_BY_PORT.items()}
    # The catalog lists the model's expected series keys without opening a database connection.
    try:
        scenarios = expected_scenarios(CANONICAL_SOURCE) | expected_scenarios(CAPE_SOURCE)
    except (OSError, ValueError):
        raise MissingRequiredDataError(("the configured freight forecast series catalog",)) from None
    return tuple({
        "port_id": port_by_route[route],
        "route_id": route,
        "vessel_id": f"synthetic-{vessel.lower()}",
        "commodity": commodity,
        "booking_available": (route, vessel, commodity) in BOOKING_SPOT_ASSUMPTIONS,
    } for route, vessel, commodity in sorted(scenarios))


def forecast_evidence(forecast, *, used_for_pricing):
    return {
        "route_id": forecast.route_id,
        "vessel_class": forecast.vessel_class,
        "commodity": forecast.commodity,
        "assessment_date": forecast.as_of_date.isoformat(),
        "target_date": forecast.target_date.isoformat(),
        "latest_observation_date": forecast.latest_observation_date.isoformat(),
        "horizon_days": forecast.horizon_days,
        "q10_calibrated": float(forecast.q10_calibrated),
        "q50": float(forecast.q50),
        "q90_calibrated": float(forecast.q90_calibrated),
        "rate_unit": forecast.rate_unit,
        "model_sha256": forecast.model_sha256,
        "observation_source": forecast.observation_source,
        "used_for_pricing": used_for_pricing,
    }


def solve_joint_booking(request, cargo, vessels, port, checks):
    origin, schedule = request.as_of, request.booking_schedule
    offsets = sorted(schedule.booking_offsets) if schedule else [0, 30, 60]
    deadline = request.delivery_deadline or origin + timedelta(days=BOOKING_DEFAULT_DELIVERY_DAYS)
    route = ROUTE_BY_PORT.get(port.port_id)
    synthetic_tide = bool(port.requires_tide_window and schedule and schedule.use_synthetic_haldia_tides
                          and origin == BOOKING_DEMO_DATE and cargo.commodity == "thermal_coal")
    checks_by_vessel = {check.vessel_id: check for check in checks}
    rejected, metadata, distributions, options = [], {}, [], []
    adapter = None
    for vessel in vessels:
        check = checks_by_vessel[vessel.vessel_id]
        vessel_class = vessel.vessel_class
        for offset in offsets:
            candidate_id = f"{vessel.vessel_id}|{BOOKING_OPTION_IDS[offset]}"
            identity = {"vessel_id": vessel.vessel_id, "vessel": vessel_class, "booking_offset": offset}
            metadata[candidate_id] = identity
            forecast = spot = None
            if check.status is FeasibilityStatus.INFEASIBLE:
                kind, reasons = "physical", list(check.rejection_reasons)
            elif port.requires_tide_window and not synthetic_tide:
                kind = "missing_operational_data"
                reasons = ["A compatible dated Haldia tide and arrival schedule is unavailable. "
                           "The opt-in 8 m development assumption applies to thermal coal on 2025-09-01 only."]
            elif check.status is not FeasibilityStatus.FEASIBLE or not route:
                kind, reasons = "missing_operational_data", list(check.rejection_reasons)
                if not reasons:
                    reasons.append("Required port or berth reference inputs are unavailable.")
                if not route:
                    reasons.append("No supported booking route exists for this destination.")
            else:
                kind, reasons = "", []

            if kind != "physical" and route and offset:
                if adapter is None:
                    # A failed snapshot invalidates a comparison that includes future bookings.
                    adapter = load_frozen_forecasts()
                try:
                    forecast = adapter.predict_distribution(route, vessel_class, cargo.commodity, origin, offset)
                except ForecastAdapterError as error:
                    kind = kind or "missing_forecast"
                    reasons.append(f"Forecast unavailable for {vessel_class} at +{offset} days: {error}")
                else:
                    distributions.append(forecast_evidence(forecast, used_for_pricing=not reasons))

            if kind != "physical" and offset == 0:
                # The audited spot assumptions apply only on the reference assessment date.
                spot = BOOKING_SPOT_ASSUMPTIONS.get((route, vessel_class, cargo.commodity)) if origin == BOOKING_DEMO_DATE else None
                if spot is None:
                    kind = kind or "missing_spot"
                    reasons.append("No applicable spot freight rate is available for this vessel and assessment date.")

            if reasons:
                rejected.append({
                    "candidate_id": candidate_id, **identity, "rejection_type": kind,
                    "rejection_classification": "INFEASIBLE" if kind == "physical" else "INSUFFICIENT_DATA",
                    "reasons": reasons,
                })
            else:
                options.append(BookingOption(
                    candidate_id, offset, BOOKING_ALTERNATIVES[offset], spot_freight_rate=spot,
                    forecast=forecast, provenance_reference="Audited synthetic direct booking scope",
                ))

    wet = convert_quantity_basis(cargo.quantity_tonnes, from_basis=cargo.weight_basis,
                                 to_basis=WeightBasis.WMT, moisture_percent=cargo.moisture_percent)
    dry = convert_quantity_basis(cargo.quantity_tonnes, from_basis=cargo.weight_basis,
                                 to_basis=WeightBasis.DMT, moisture_percent=cargo.moisture_percent)
    oracle = None
    if options:
        explanation, oracle = price_booking_options(
            request, cargo, port, options, metadata, dry, deadline, synthetic_tide,
        )
    else:
        missing = any(row["rejection_classification"] == "INSUFFICIENT_DATA" for row in rejected)
        explanation = {
            "solver_status": "INSUFFICIENT_DATA" if missing else "INFEASIBLE", "selected_plan": None,
            "expected_cost": None, "cost_breakdown": [], "alternatives": [], "runner_up": None,
            "constraint_explanations": [], "binding_constraints": [], "rejected_candidates": [],
            "warnings": ["No selected vessel and booking combination had both usable inputs and eligible physical constraints."],
            "assumptions": [],
        }

    explanation["rejected_candidates"].extend(rejected)
    explanation["forecast_distributions"] = distributions
    selected = explanation["selected_plan"]
    if selected:
        selected.update(cargo_quantity_tonnes=cargo.quantity_tonnes, cargo_basis=cargo.weight_basis.value,
                        cargo_quantity_wmt=wet, cargo_quantity_dmt=dry, route_id=route, port_id=port.port_id,
                        berth_id=port.berth.berth_id, transportation_mode="direct")
        if any(row["rejection_classification"] == "INSUFFICIENT_DATA" for row in explanation["rejected_candidates"]):
            explanation["warnings"].append(
                "Incomplete comparison. The recommendation is cheapest among the evaluated feasible vessel and booking combinations."
            )
    explanation["assumptions"].append(
        "Synthetic direct booking scope. Voyage and port work use the existing fixture durations. Waiting costs USD 800/day. "
        "Freight and congestion use the existing independence assumption. Spot rates, where available, are development assumptions."
    )
    if synthetic_tide:
        explanation["warnings"].append(
            "Synthetic Haldia tide assumption: 8 m allowable draft at modeled berth entries from "
            "2025-09-01 through 2025-11-20. No historical tide or berth availability is confirmed."
        )
    immediate = min(
        (row for row in explanation["alternatives"] if row["booking_offset"] == 0),
        key=lambda row: row["objective_cost"], default=None,
    )
    if selected and selected["booking_offset"] == 0:
        immediate = {"objective_cost": explanation["expected_cost"], "vessel": selected["vessel"]}
    optimized = explanation["expected_cost"]
    immediate_cost = immediate["objective_cost"] if immediate else None
    savings = immediate_cost - optimized if immediate_cost is not None and optimized is not None else None
    comparison_reason = None
    if savings is None:
        if 0 not in offsets:
            comparison_reason = "Immediate booking was not selected for evaluation."
        elif not immediate:
            comparison_reason = "No feasible and priced immediate booking for the selected vessels."
        else:
            comparison_reason = "No feasible optimized booking cost is available."
    explanation["booking_comparison"] = {
        "immediate_vessel": immediate["vessel"] if immediate else None, "immediate_cost": immediate_cost,
        "optimized_vessel": selected["vessel"] if selected else None,
        "optimized_booking_date": selected["schedule"]["booking_date"] if selected else None,
        "optimized_cost": optimized, "savings": savings,
        "savings_percent": 100 * savings / immediate_cost if savings is not None and immediate_cost else None,
        "reason": comparison_reason,
    }
    provenance = [{"classification": "synthetic", "source_reference": "Sprint 3 physical fixtures and audited synthetic booking assumptions"}]
    if adapter and distributions:
        provenance.append({"classification": "research", "source_reference": adapter.observation_source,
                           "model_sha256": adapter.model_sha256, "calibration_sha256": adapter.calibration_sha256})
    return explanation, oracle, provenance


def price_booking_options(request, cargo, port, options, metadata, dry, deadline, synthetic_tide):
    origin = request.as_of
    provenance = Provenance("Sprint 3 synthetic booking congestion assumptions", DataStatus.ASSUMED)
    congestion = tuple(
        CongestionScenario(name, port.port_id, wait, weight, provenance, "synthetic_test_only", "synthetic")
        for name, wait, weight in (("normal", 0, .70), ("moderate", 3, .20), ("severe", 6, .10))
    )
    validate_congestion_scenario_set(congestion)
    latest_wait = max(case.wait_days for case in congestion if case.probability_weight > 0)
    # The shared axes carry probability only. Each candidate supplies its own rates.
    quantiles = ("q10", "q50", "q90")
    rates = {option.option_id: (
        {row.quantile_id: row.freight_rate for row in generate_three_point_freight_scenarios(option.forecast)}
        if option.forecast else dict.fromkeys(quantiles, option.spot_freight_rate)
    ) for option in options}
    axes = tuple(FreightScenario(name, name, rates[options[0].option_id][name], weight)
                 for name, weight in zip(quantiles, (.30, .40, .30), strict=True))
    worlds = generate_joint_scenarios(axes, congestion)
    plans = []
    for option in options:
        booking = origin + timedelta(days=option.booking_offset_days)
        arrival = booking + timedelta(days=BOOKING_VOYAGE_DAYS)
        normal = arrival + timedelta(days=BOOKING_PORT_WORK_DAYS)
        latest = normal + timedelta(days=ceil(latest_wait))
        evidence = {
            "booking_date": booking.isoformat(),
            "voyage_start_date": booking.isoformat(),
            "estimated_arrival_date": arrival.isoformat(),
            "normal_delivery_date": normal.isoformat(),
            "latest_delivery_date": latest.isoformat(),
            "delivery_deadline": deadline.isoformat(),
        }
        reasons = []
        identity = metadata[option.option_id]
        handling = 4000.0 if identity["vessel"] == "Supramax" else 5000.0
        costs = []
        for world in worlds:
            wait = world.congestion_scenario.wait_days
            counted = BOOKING_PORT_WORK_DAYS + wait
            demurrage_days, demurrage_cost = calculate_scenario_demurrage(
                counted, 10.0, 1000.0, waiting_counts_toward_laytime=True,
            )
            freight_cost = float(Decimal(str(dry)) * rates[option.option_id][world.freight_scenario.quantile_id])
            waiting_cost = wait * 800
            on_time = (arrival - origin).days + counted <= (deadline - origin).days
            costs.append(ScenarioCostBreakdown(
                scenario_id=world.joint_scenario_id, probability_weight=world.probability_weight,
                freight_cost=freight_cost, port_charges=5000, handling_cost=handling, tidal_waiting_cost=0,
                congestion_waiting_cost=waiting_cost, demurrage_cost=demurrage_cost, lighterage_cost=0,
                transshipment_cost=0, onward_delivery_cost=5000, other_cost=0, currency="USD",
                demurrage_days=demurrage_days, total_cost=freight_cost + 10000 + handling + waiting_cost + demurrage_cost,
                feasible=on_time, rejection_reasons=() if on_time else ("Synthetic delivery deadline exceeded.",),
            ))
        if any(not cost.feasible and cost.probability_weight > 0 for cost in costs):
            reasons.append(f"Modeled delivery can be as late as {evidence['latest_delivery_date']}, after the {deadline} delivery deadline.")
        if synthetic_tide and arrival + timedelta(days=ceil(latest_wait)) > HALDIA_TIDE_END:
            reasons.append(f"Modeled berth entry falls after the synthetic Haldia tide coverage ends on {HALDIA_TIDE_END}.")
        status = FeasibilityStatus.INFEASIBLE if reasons else FeasibilityStatus.FEASIBLE
        evidence["status"] = status.value
        identity["schedule"] = evidence
        risk = calculate_risk_metrics(costs)
        plans.append(StochasticCandidatePlan(
            option.option_id, {"mode": "direct", "vessel_id": identity["vessel_id"]}, option,
            ExpectedCostBreakdown(risk.expected_cost, risk.expected_freight_cost, risk.expected_demurrage, "USD", tuple(costs)),
            risk, status, tuple(reasons),
        ))

    engine_input = StochasticOptimizationInput(
        cargo, tuple(plans), axes, congestion, worlds, tuple(plan.booking_option for plan in plans),
        origin, ValidationMode.DEVELOPMENT, "USD", DependencePolicy.INDEPENDENCE,
    )
    result = solve_stochastic(engine_input)
    oracle = verify_booking_solve(engine_input, result)
    explanation = explain_stochastic_result(engine_input, result, oracle_verification=oracle)
    selected = explanation["selected_plan"]
    if selected:
        selected.update(metadata[selected["candidate_id"]])
        selected["vessel_class"] = selected["vessel"]
        worlds_by_id = {world.joint_scenario_id: world for world in worlds}
        for cost in explanation["scenario_costs"]:
            world = worlds_by_id[cost["scenario_id"]]
            scenario = world.congestion_scenario
            cost.update(
                freight_case="spot" if selected["booking_offset"] == 0 else world.freight_scenario.quantile_id,
                congestion_case=scenario.scenario_id, waiting_days=scenario.wait_days,
            )
    for row in (*explanation["alternatives"], *explanation["rejected_candidates"]):
        row.update(metadata[row["candidate_id"]])
    for row in explanation["rejected_candidates"]:
        row["rejection_type"] = "schedule"
    return explanation, oracle


def verify_booking_solve(engine_input, result):
    if result.status is SolverStatus.SOLVER_UNAVAILABLE:
        raise ScipUnavailableError("SCIP is unavailable.")
    if result.status not in (SolverStatus.OPTIMAL, SolverStatus.INFEASIBLE):
        raise RuntimeError(f"Unexpected stochastic solver status: {result.status.value}")
    comparison = verify_stochastic_milp_result(engine_input, result)
    if not comparison.verified:
        raise RuntimeError(f"Independent stochastic oracle disagreed: {comparison.mismatches}")
    return {"verified": True, "mismatches": list(comparison.mismatches),
            "evaluated_candidates": result.evaluated_candidates}
