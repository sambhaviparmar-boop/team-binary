import importlib


MODULES = (
    "optimization",
    "optimization.final_recommendation.api_contract",
    "optimization.reference_data.config",
    "optimization.physical_feasibility.constraints",
    "optimization.cost_and_uncertainty.cost_calculator",
    "optimization.reference_data.data_loader",
    "optimization.final_recommendation.explainer",
    "optimization.freight_forecasting.forecast_adapter",
    "optimization.independent_verification.oracle",
    "optimization.cost_and_uncertainty.scenario_generator",
    "optimization.cargo_request.schemas",
    "optimization.optimization.solver",
    "optimization.optimization.stochastic_solver",
    "optimization.transportation_alternatives.tide_optimizer",
    "optimization.physical_feasibility.vessel_intake",
)


def test_sprint3_modules_import():
    for module_name in MODULES:
        assert importlib.import_module(module_name)
