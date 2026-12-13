"""Local-only Sprint 3 reviewer console."""

from dataclasses import replace
from datetime import date, timedelta
import json
from pathlib import Path
import sys

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from sprint3.demo import demo_adapter as demo
except ImportError as error:
    st.error("Demo dependencies are missing. Install the project and demo requirements.")
    st.caption(f"Missing dependency: {error.name or 'unknown'}")
    st.stop()

st.set_page_config(page_title="FreightIQ | Sprint 3", page_icon="⚓", layout="wide")
st.markdown("""
<style>
.block-container {max-width: 1440px; padding-top: 2.7rem;}
.masthead {background: #0c2540; border-radius: 12px; color: white; padding: 1.8rem 2rem;}
.masthead h1 {color: white; font-size: clamp(1.55rem, 3vw, 2.65rem); padding: 0;}
.masthead p {color: #b9d6e7; margin: .4rem 0 0;}
.masthead strong {color: #72e0d5; font-size: .75rem; letter-spacing: .08em;}
div[data-testid="stMetric"] {border: 1px solid #dce6f0; background: white; border-radius: 9px; padding: .75rem;}
div[data-testid="stMetricValue"] {font-size: 1.20rem; line-height: 1.35;}
div[data-testid="stMetricValue"] > div {white-space: normal; overflow-wrap: anywhere;}
</style>
<div class="masthead">
<strong>DEVELOPMENT DEMONSTRATION — NOT FOR COMMERCIAL PROCUREMENT</strong>
<h1>FreightIQ — Intelligent Maritime Transportation Optimizer</h1>
<p>Sprint 3 | Mathematical Optimization and Decision Intelligence</p>
</div>
""", unsafe_allow_html=True)


@st.cache_data(ttl=60, show_spinner=False)
def status():
    return demo.system_status()


@st.cache_data(ttl=120, show_spinner=False)
def evidence():
    return demo.historical_evidence()


def table(rows, key=None):
    if not rows:
        return
    frame = pd.DataFrame(rows)
    if "Status" in frame:
        def color(value):
            value = str(value).lower()
            if value == "feasible":
                return "color: #007762; font-weight: 600"
            if value in {"infeasible", "rejected", "insufficient_data"}:
                return "color: #a44317; font-weight: 600"
            return ""
        st.dataframe(frame.style.map(color, subset=["Status"]), hide_index=True, width="stretch")
    else:
        st.dataframe(frame, hide_index=True, width="stretch")
    if key:
        st.download_button("Download CSV", frame.to_csv(index=False), f"{key}.csv",
                           "text/csv", key=f"csv-{key}")


def money(value):
    return "—" if value is None else f"${value:,.2f}"


def label_plan(result):
    plan = result.get("recommendation", {}).get("selected_plan")
    return plan.get("candidate_id", "—") if plan else "—"


def safe_run(inputs):
    try:
        with st.spinner("Evaluating candidates and checking the independent oracle…"):
            return demo.run(inputs)
    except (ValueError, RuntimeError, OSError) as error:
        # Raw exception strings are not shown: some data clients include DSNs.
        reason = str(error)
        safe_prefixes = ("Select", "Delivery", "The booking", "Severe congestion", "Stochastic booking",
                         "Frozen forecast bundle checksum")
        message = reason if reason.startswith(safe_prefixes) else (
            "The request could not be evaluated. Check dates, supported combinations, references and system availability."
        )
        return {"status": "BLOCKED", "error": message, "diagnostic": type(error).__name__, "inputs": inputs}


def overview(result):
    payload = result.get("recommendation", {})
    plan = payload.get("selected_plan") or {}
    oracle = result.get("oracle")
    status_text = result["status"]
    inputs = result["inputs"]
    st.caption(f"Submitted request: {inputs.quantity:,.0f} {inputs.basis} · "
               f"{inputs.commodity.replace('_', ' ')} · {inputs.port} · {inputs.assessment}")
    if result.get("error"):
        st.error(result["error"])
    if oracle and not oracle["verified"]:
        st.error("The independent oracle disagreed. This result is not verified.")
    if not plan:
        st.warning(f"{status_text} — no recommendation was issued.")
    vessel = plan.get("vessel") or plan.get("vessel_class")
    port = plan.get("port") or plan.get("port_id")
    if plan and result["inputs"].mode == "Stochastic":
        vessel, port = "Panamax", "Paradip"
    cards = st.columns(6)
    booking = plan.get("booking_offset", plan.get("booking_offset_days"))
    for col, title, value in zip(cards, ("Vessel", "Destination", "Mode", "Booking", "Total cost", "Oracle"),
                                 (vessel or "—", port or "—",
                                  plan.get("transportation_mode") or ("Direct" if plan else "—"),
                                  ("Now" if booking == 0 else f"+{booking} days") if booking is not None else "—",
                                  money(result.get("objective")),
                                  ("Agrees" if oracle["verified"] else "Disagrees") if oracle else "Not run")):
        col.metric(title, value)
    if result.get("solver"):
        st.caption(f"{result['solver']} · {result.get('version')} · {status_text} · {result['seconds']:.3f} s")
    st.caption("The solver selects one complete feasible candidate from a bounded set. Operational readiness: no.")
    costs = pd.DataFrame(payload.get("cost_breakdown", []))
    if not costs.empty and {"cost_code", "amount"} <= set(costs):
        costs = costs[~costs.cost_code.str.contains("total|subtotal", case=False)]
        if "included_in_freight" in costs:
            costs = costs[~costs["included_in_freight"].eq(True)]
        if not costs.empty:
            st.subheader("Transportation cost")
            st.bar_chart(costs.groupby("cost_code")["amount"].sum(), horizontal=True, color="#007D82")
    baseline = result.get("baselines")
    if baseline:
        st.subheader("Baseline policies")
        st.caption("B0/B1 select a vessel using their existing policies, then use the same physical checks "
                   "and vessel-specific freight and charge schedules as FreightIQ.")
        table(baseline)
        st.bar_chart(pd.DataFrame(baseline).set_index("Plan")["Complete cost (USD)"], color="#286596")
    if result.get("feasibility"):
        st.subheader("Physical screening")
        table(result["feasibility"])
    with st.expander("Solver, oracle and recommendation evidence"):
        summary = {k: result[k] for k in ("evaluated", "feasible", "variables", "constraints", "equivalent", "oracle", "diagnostic")
                   if k in result}
        if summary:
            st.json(summary)
        for key in ("runner_up", "rejected_candidates", "binding_constraints", "risk_metrics", "assumptions", "data_provenance"):
            if payload.get(key):
                st.write(key.replace("_", " ").capitalize(), payload[key])
        if result.get("payload"):
            st.code(result["payload"], language="json")
            st.download_button("Download recommendation JSON", result["payload"], "recommendation.json",
                               "application/json")


def forecast_chart(pair, spot):
    frame = pd.DataFrame([{
        "Target": p.target_date, "Horizon": p.horizon_days, "Q10": float(p.q10_calibrated),
        "Q50": float(p.q50), "Q90": float(p.q90_calibrated), "Spot": spot,
    } for p in pair])
    base = alt.Chart(frame).encode(x=alt.X("Target:T", title="Forecast target date"))
    interval = base.mark_area(opacity=.22, color="#007D82").encode(y="Q10:Q", y2="Q90:Q")
    quantiles = base.transform_fold(["Q10", "Q50", "Q90", "Spot"], as_=["Series", "USD/DMT"]).mark_line(
        point=True).encode(y="USD/DMT:Q", color=alt.Color("Series:N", scale=alt.Scale(
            domain=["Q10", "Q50", "Q90", "Spot"], range=["#439595", "#004E71", "#439595", "#AA6534"])),
        tooltip=["Target:T", "Series:N", alt.Tooltip("USD/DMT:Q", format=".2f")])
    st.altair_chart((interval + quantiles).interactive(), width="stretch")
    table(frame.to_dict("records"))
    p = pair[0]
    st.caption(f"{p.route_id} · {p.vessel_class} · {p.commodity} · as of {p.as_of_date} · {p.rate_unit} · "
               f"{p.observation_source} · {getattr(p, 'data_classification', getattr(p, 'forecast_status', 'research'))}")
    with st.expander("Frozen model and calibration"):
        st.write(p.model_identifier, getattr(p, "validation_status", getattr(p, "forecast_status", "research")))
        st.code(p.model_sha256)
        st.caption("Spot is a reviewer-supplied synthetic assumption, not a market quote.")


if "preset" not in st.session_state:
    st.session_state.update(preset=next(iter(demo.PRESETS)), epoch=0)

available = status()
with st.expander("System availability", expanded=True):
    columns = st.columns(4)
    for i, (name, value) in enumerate(available.items()):
        columns[i % 4].metric(name, value)

with st.sidebar:
    st.header("Cargo request")
    selected = st.selectbox("Reviewer scenario", list(demo.PRESETS))
    buttons = st.columns(2)
    load = buttons[0].button("Load Demo Scenario")
    reset = buttons[1].button("Reset Inputs")
    if load or reset:
        st.session_state.update(preset=selected if load else st.session_state.preset,
                                epoch=st.session_state.epoch + 1)
        for key in ("current", "previous", "what_if", "preview_forecast"):
            st.session_state.pop(key, None)
    preset = demo.PRESETS[st.session_state.preset]
    epoch = st.session_state.epoch
    st.caption(f"Loaded: {st.session_state.preset}")
    mode = st.selectbox("Optimization mode", ("Deterministic", "Stochastic", "Transportation", "Transshipment"),
                        index=("Deterministic", "Stochastic", "Transportation", "Transshipment").index(preset.mode),
                        key=f"mode-{epoch}")
    transfer_mode = mode in {"Transportation", "Transshipment"}
    stochastic_mode = mode == "Stochastic"
    default = preset if mode == preset.mode else next(p for p in demo.PRESETS.values() if p.mode == mode)
    source = "research_csv"
    selected_publication = None
    if stochastic_mode:
        source = st.selectbox("Stochastic forecast observations", ("research_csv", "database", "published_local", "published_database"),
            format_func=lambda v: {"research_csv": "Checksummed CSV", "database": "PostgreSQL (read-only)",
                                   "published_local": "Latest local research publication",
                                   "published_database": "Latest synchronized research database publication"}[v])
        if source in {"published_local", "published_database"}:
            try:
                catalog = demo.published_catalog(source)
            except (ValueError, OSError, KeyError, TypeError, demo.psycopg.Error):
                catalog = []
                st.warning("The selected research publication source is unavailable or could not be verified. Optimization is blocked.")
            eligible = [item for item in catalog if item["eligible"]]
            if catalog:
                by_origin = {item["origin"]: item for item in catalog}
                origins = sorted(by_origin, reverse=True)
                default_origin = max((item["origin"] for item in eligible), default=origins[0])
                origin = st.selectbox("Published forecast origin", origins, index=origins.index(default_origin),
                    format_func=lambda d: str(d) + ("" if by_origin[d]["eligible"] else " - unavailable on origin date"))
                selected_publication = by_origin[origin]
                st.caption(f"Origin: {origin} | Observation cutoff: {selected_publication['cutoff']} ? "
                           f"Publication: {selected_publication['kind']} | Source: "
                           f"{'verified local research ledger' if source == 'published_local' else 'read-only research database'}")
                st.warning("RESEARCH_ONLY_UNAPPROVED_SIMULATION - synthetic research evidence; not an operational recommendation.")
                if not selected_publication["eligible"]:
                    st.error("This publication became available after its origin date and cannot be used for that planning date.")
            else:
                st.warning("No verified local research publications are available.")
    assessment_default = selected_publication["origin"] if selected_publication else default.assessment
    deadline_default = assessment_default + timedelta(days=80) if selected_publication else default.deadline
    with st.form(f"cargo-{epoch}-{mode}"):
        request_id = st.text_input("Request identifier", default.request_id, disabled=transfer_mode)
        quantity = st.number_input("Cargo quantity (tonnes)", min_value=1.0, value=float(default.quantity),
                                   step=1000.0, disabled=mode == "Transshipment")
        basis = st.selectbox("Measurement basis", ("WMT", "DMT"), disabled=stochastic_mode or transfer_mode)
        moisture = st.number_input("Moisture (%)", 0.0, 99.0, float(default.moisture), disabled=transfer_mode)
        commodity = st.selectbox("Commodity", ("coking_coal",), format_func=lambda s: s.replace("_", " ").title())
        st.selectbox("Origin", ("Paradip" if transfer_mode else "Hay Point",))
        st.selectbox("Destination port", (default.port,))
        vessels = st.multiselect("Vessel classes", default.vessels, default=default.vessels, disabled=stochastic_mode or transfer_mode)
        assessment = st.date_input("Assessment date", assessment_default, disabled=transfer_mode or source in {"published_local", "published_database"}, key=f"assessment-{epoch}-{mode}-{assessment_default}-{source}")
        deadline = st.date_input("Delivery deadline (stochastic only)", deadline_default, disabled=not stochastic_mode, key=f"deadline-{epoch}-{mode}-{assessment_default}-{source}")
        horizons = st.multiselect("Booking alternatives (days)", [0, 30, 60], default=[0, 30, 60],
                                  disabled=not stochastic_mode)
        spot = st.number_input("Synthetic spot freight (USD/DMT)", min_value=.01,
                               value=52.0 if stochastic_mode else 112.0, disabled=not stochastic_mode)
        validation = st.selectbox("Reference validation", ("development", "operational"),
                                  index=int(default.validation == "operational"), disabled=mode != "Deterministic")
        submitted = st.form_submit_button("Run Optimization", type="primary", disabled=source in {"published_local", "published_database"} and (not selected_publication or not selected_publication["eligible"]))
    if submitted:
        inputs = replace(default, request_id=request_id, quantity=quantity, moisture=moisture,
                         basis=basis, commodity=commodity, vessels=tuple(vessels), assessment=assessment,
                         deadline=deadline if stochastic_mode else None, horizons=tuple(horizons),
                         spot=spot, validation=validation, forecast_source=source)
        st.session_state.previous = st.session_state.get("current")
        st.session_state.pop("what_if", None)
        st.session_state.pop("preview_forecast", None)
        st.session_state.current = safe_run(inputs)

current = st.session_state.get("current")
tabs = st.tabs(["Overview & Optimization", "Vessel Feasibility", "Freight Forecasts", "Tide & Alternatives",
                "Stochastic Scenarios", "What-if Analysis", "Architecture & Flow", "Verification & Status"])
with tabs[0]:
    st.subheader("Optimization result")
    if current:
        overview(current)
    else:
        st.info("Load a reviewer scenario, then select Run Optimization in the sidebar.")
        st.markdown("**Start with direct vessel selection**, then try Haldia lighterage or stochastic booking. "
                    "The system checks above reflect the current local environment.")
with tabs[1]:
    st.subheader("Vessel feasibility")
    table(current.get("feasibility", []) if current else [], "vessel-feasibility")
    if not current or not current.get("feasibility"):
        st.caption("Run a direct or stochastic case to inspect vessel constraints.")
with tabs[2]:
    st.subheader("Frozen freight forecast")
    pair = current.get("forecasts") if current else None
    if pair:
        forecast_chart(pair, current["inputs"].spot)
    with st.form("forecast-preview"):
        st.caption("Explore any model-supported combination independently of a solver run.")
        try:
            adapter = demo.forecast_adapter()
            combinations = sorted(adapter.support_matrix)
        except (RuntimeError, OSError, ValueError):
            combinations = []
        combo = st.selectbox("Route / vessel / commodity", combinations, index=0 if combinations else None,
                             format_func=lambda x: " / ".join(x))
        as_of = st.date_input("Forecast assessment", demo.FORECAST_DATE)
        preview = st.form_submit_button("Load frozen 30/60-day quantiles", disabled=not combinations)
    if preview:
        st.session_state.pop("preview_forecast", None)
        try:
            st.session_state.preview_forecast = demo.forecasts(
                replace(demo.PRESETS["D · Stochastic booking"], route=combo[0], commodity=combo[2], assessment=as_of), combo[1]
            )
        except (RuntimeError, ValueError, OSError):
            st.error("No verified forecast for this combination and assessment date.")
    if st.session_state.get("preview_forecast"):
        forecast_chart(st.session_state.preview_forecast, 52.0)
    with st.expander("Published research forecast replay"):
        st.caption("Replays the latest eligible verified database publication at its recorded availability time. "
                   "The original 8 December fixture remains available in the standalone validation module.")
        published_vessel = st.selectbox("Research fixture vessel", ("Capesize", "Panamax"))
        try:
            replay_origins = sorted((item["origin"] for item in demo.published_catalog("published_database")
                                     if item["eligible"]), reverse=True)
        except (RuntimeError, ValueError, OSError, demo.psycopg.Error):
            replay_origins = []
        replay_origin = st.selectbox("Verified replay origin", replay_origins,
                                     index=0 if replay_origins else None)
        if st.button("Run published research replay", disabled=not replay_origins):
            st.session_state.pop("publication", None)
            try:
                with st.spinner("Reading the verified research publication…"):
                    st.session_state.publication = demo.published_replay(published_vessel, replay_origin)
            except (RuntimeError, ValueError, OSError, demo.psycopg.Error):
                st.warning("Blocked: the verified research publication or its read-only connection is unavailable.")
        if st.button("Run original 8 December fixture"):
            st.session_state.pop("legacy_publication", None)
            try:
                st.session_state.legacy_publication = demo.published_legacy_replay(published_vessel)
            except (RuntimeError, ValueError, OSError, demo.psycopg.Error):
                st.warning("Original fixture blocked: no publication was verified as available at its historical planning time.")
        if legacy := st.session_state.get("legacy_publication"):
            st.caption(f"Original 8 December fixture | planning as of {legacy['planning_as_of']}")
            st.write(legacy["solver"], legacy["oracle"])
        if publication := st.session_state.get("publication"):
            st.caption(f"RESEARCH_ONLY_UNAPPROVED_SIMULATION | origin {publication['publication_origin']} | "
                       f"{publication['publication_kind']} | planning as of {publication['planning_as_of']}")
            st.write(publication["solver"], publication["oracle"])
            table(publication["recommendation"].get("forecast_distributions", []))
with tabs[3]:
    st.subheader("Tide, lighterage and transshipment")
    st.caption("All displayed tariffs, port limits and schedules are synthetic fixtures. Formal Dhamra S2 remains blocked.")
    if current and current.get("intake"):
        intake = current["intake"]
        columns = st.columns(4)
        columns[0].metric("Retained (WMT)", f"{intake.retained_quantity_wmt:,.1f}")
        columns[1].metric("Transferred (WMT)", f"{intake.lightered_quantity_wmt:,.1f}")
        columns[2].metric("Post-transfer draft (m)", intake.post_lighterage_draft_m or "—")
        columns[3].metric("Transfer (hours)", f"{intake.transfer_duration_hours:,.1f}")
        st.bar_chart(pd.DataFrame([{"Plan": "Panamax", "Retained": intake.retained_quantity_wmt,
                                   "Transferred": intake.lightered_quantity_wmt}]).set_index("Plan"),
                     horizontal=True, stack=True, color=["#1B537F", "#17A49C"])
        table(current["choices"], "transport-options")
        table(current["legs"], "transport-legs")
        table(current["allocations"], "cargo-conservation")
        with st.expander("Lighterage calculation and cost lines"):
            st.write(intake.feasibility_status.value, list(intake.rejection_reasons))
            if intake.cost_breakdown:
                table([{"Charge": c.cost_code, "USD": c.amount} for c in intake.cost_breakdown.lines])
    else:
        st.info("Run scenario B or C to see actual transportation alternatives.")
    with st.expander("Draft–intake approximation"):
        st.latex(r"Q_{max}=Q_{usable}\frac{d_{allowable}-d_{light}}{d_{laden}-d_{light}}")
        st.caption("The engine applies clipping and infeasibility rules. This is not a hydrostatic survey.")
with tabs[4]:
    st.subheader("Joint freight and congestion scenarios")
    if current and current.get("scenarios"):
        st.caption("Q10/Q50/Q90 use discrete development weights (30% / 40% / 30%), not probabilities implied by the quantiles.")
        table(current["congestion"])
        frame = pd.DataFrame(current["scenarios"])
        booking = st.selectbox("Booking offset (days)", frame.Booking.unique())
        active = frame[frame.Booking == booking]
        chart = alt.Chart(active).mark_circle(size=100).encode(
            x=alt.X("total_cost:Q", title="Total scenario cost (USD)"),
            y=alt.Y("probability_weight:Q", title="Joint probability"),
            color="Congestion:N", tooltip=["Freight", "Congestion", "probability_weight", "total_cost", "feasible"],
        ).interactive()
        st.altair_chart(chart, width="stretch")
        table(active.drop(columns=["Booking"]).to_dict("records"), "joint-scenario-costs")
        table(current["choices"])
        st.latex(r"\mathbb{E}[C]=\sum_s p_s C_s")
    else:
        st.info("Run stochastic scenario D to build a joint scenario table.")
with tabs[5]:
    st.subheader("What-if analysis")
    if current and not current.get("error") and current["inputs"].mode != "Transshipment":
        original = current["inputs"]
        with st.form("what-if"):
            changes = {"quantity": st.number_input("New cargo quantity", min_value=1.0,
                                                   value=float(original.quantity), step=1000.0)}
            if original.mode != "Transportation":
                changes["moisture"] = st.number_input("New moisture (%)", 0.0, 99.0, float(original.moisture))
            if original.mode == "Transportation":
                changes.update(
                    draft=st.number_input("Allowable tide draft (m)", .1, 20.0, original.draft),
                    tariff=st.number_input("Synthetic lighterage charge (USD/WMT)", .01, 500.0, original.tariff),
                    throughput=st.number_input("Transfer throughput (WMT/day)", min_value=1.0, value=float(original.throughput)),
                )
            if original.mode == "Stochastic":
                changes.update(
                    spot=st.number_input("New synthetic spot rate (USD/DMT)", min_value=.01, value=original.spot),
                    congestion_days=st.number_input("Severe congestion delay (days)", 0.0, 60.0, original.congestion_days),
                    congestion_probability=st.slider("Severe congestion probability", 0.0, .8, original.congestion_probability),
                    demurrage_rate=st.number_input("Demurrage (USD/day)", min_value=0.0, value=original.demurrage_rate),
                    laytime=st.number_input("Laytime (days)", min_value=0.0, value=original.laytime),
                    deadline=st.date_input("New delivery deadline", original.deadline),
                    horizons=tuple(st.multiselect("New booking offsets", [0, 30, 60], default=list(original.horizons))),
                )
            if st.form_submit_button("Recalculate and rerun SCIP"):
                st.session_state.what_if = safe_run(replace(original, **changes))
        modified = st.session_state.get("what_if")
        if modified:
            table([{"Input": label, "Selected plan": label_plan(result), "Cost": money(result.get("objective")),
                    "Status": result["status"], "Oracle": result.get("oracle", {}).get("verified"),
                    "Booking (days)": (result.get("recommendation", {}).get("selected_plan") or {}).get("booking_offset"),
                    "Feasible candidates": result.get("feasible")}
                    for label, result in (("Original", current), ("What-if", modified))])
            if current.get("objective") is not None and modified.get("objective") is not None:
                st.metric("Change in total cost", money(modified["objective"] - current["objective"]))
            if modified.get("error"):
                st.error(modified["error"])
        st.caption("Only controls wired to the selected fixture are shown. Vessel light/laden draft, tide arrival "
                   "schedule, port handling tariff and transshipment service cost are fixed in this demo.")
    else:
        st.info("Run a supported direct, lighterage or booking case first. The two-leg transshipment fixture is fixed.")
with tabs[6]:
    st.subheader("Architecture and execution flow")
    st.caption("The order describes the decision process. Shared code can execute more than once or be skipped.")
    trace = current.get("trace", {}) if current else {}
    stages = [
        (2, "Cargo request", "cargo_request/schemas.py", "CargoRequest", "Python dataclasses", "Cargo → typed request"),
        (3, "Reference data", "reference_data/config.py", "load_vessel_specs / load_port_constraints", "tomllib", "Fixtures → vessel and berth records"),
        (4, "Physical feasibility", "physical_feasibility/constraints.py; vessel_intake.py", "evaluate_candidate_feasibility / maximum_cargo_intake", "Python", "Cargo and vessel → passed/failed limits"),
        (5, "Transportation alternatives", "transportation_alternatives/tide_optimizer.py; transfer_optimizer.py", "evaluate_tide_slots / evaluate_lighterage / evaluate_transshipment", "datetime", "Tides and transfer services → plan candidates"),
        (6, "Freight forecasting", "freight_forecasting/forecast_adapter.py", "FrozenForecastAdapter.predict_distribution", "LightGBM", "Dated history → Q10/Q50/Q90"),
        (7, "Cost and uncertainty", "cost_and_uncertainty/cost_calculator.py; scenario_generator.py", "calculate_direct_cost_breakdown / generate_joint_scenarios", "decimal", "Charges and scenarios → costs"),
        (8, "OR-Tools optimization", "optimization/solver.py; stochastic_solver.py", "solve_deterministic / solve_stochastic / solve_transportation_candidates", "OR-Tools / SCIP", "Candidates → feasible optimum"),
        (9, "Independent verification", "independent_verification/oracle.py", "verify_*", "Independent enumeration", "Same inputs → separate check"),
        (10, "Final recommendation", "final_recommendation/explainer.py; api_contract.py", "explain_* / build_recommendation_response", "JSON", "Solver and oracle → versioned response"),
    ]
    table([{"Stage": f"{n:02} · {label}", "Files under sprint3/optimization/": files, "Interface": fn,
            "Library": library, "Input → output": flow, "Status": trace.get(n, "Not run")}
           for n, label, files, fn, library, flow in stages])
with tabs[7]:
    st.subheader("Verification and project status")
    st.warning("Synthetic fixture acceptance is not formal operational acceptance. S2 remains blocked; no commercial deployment is approved.")
    report = demo.ROOT / "sprint3/reports/SPRINT3_FINAL_REPORT.md"
    with st.expander("Development milestones and known blockers", expanded=True):
        source = report.read_text(encoding="utf-8")
        milestones = source.split("## Milestones\n", 1)[1].split("\n## ", 1)[0]
        st.caption("Historical verification snapshot · December 2026 · sprint3/reports/SPRINT3_FINAL_REPORT.md")
        st.markdown(milestones)
    with st.expander("Regression and database verification snapshot"):
        for section in ("Environment and regression", "Database, data sources, and model"):
            if f"## {section}\n" in source:
                st.markdown(f"**{section}**")
                st.markdown(source.split(f"## {section}\n", 1)[1].split("\n## ", 1)[0])
    with st.expander("Dataset validation snapshot"):
        data = json.loads((report.parent / "DATASET_VALIDATION_RESULTS.json").read_text())
        st.caption("Historical project artifact · December 2026 · sprint3/reports/DATASET_VALIDATION_RESULTS.json")
        st.json(data, expanded=False)
    with st.expander("Archived acceptance, baseline, replay and sensitivity"):
        archive, stamp = evidence()
        if stamp:
            st.caption(f"Historical synthetic evidence · PostgreSQL · recorded {stamp}")
            for mode in ("acceptance", "baseline", "replay", "sensitivity"):
                st.markdown(f"**{mode.title()}**")
                st.json(archive.get(mode, {}), expanded=False)
        else:
            st.info("No evidence row is readable through this connection. The consolidated report retains "
                    "historical S1–S10, baseline, replay and sensitivity details.")
            st.caption("December 2026 report: 9 synthetic passes, S2 blocked; 14 evaluated sensitivity dimensions. "
                       "These are historical, not fresh test results.")
    st.caption("Database and frozen artifact status are actual cached probes above; regression tests are not run on page refresh.")
