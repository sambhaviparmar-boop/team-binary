import importlib


MODULES = (
    "sprint3.optimization",
    "sprint3.optimization.final_recommendation.api_contract",
    "sprint3.optimization.reference_data.config",
    "sprint3.optimization.physical_feasibility.constraints",
    "sprint3.optimization.cost_and_uncertainty.cost_calculator",
    "sprint3.optimization.reference_data.data_loader",
    "sprint3.optimization.final_recommendation.explainer",
    "sprint3.optimization.freight_forecasting.forecast_adapter",
    "sprint3.optimization.independent_verification.oracle",
    "sprint3.optimization.cost_and_uncertainty.scenario_generator",
    "sprint3.optimization.cargo_request.schemas",
    "sprint3.optimization.optimization.solver",
    "sprint3.optimization.optimization.stochastic_solver",
    "sprint3.optimization.transportation_alternatives.tide_optimizer",
    "sprint3.optimization.physical_feasibility.vessel_intake",
)


def test_sprint3_modules_import():
    for module_name in MODULES:
        assert importlib.import_module(module_name)
