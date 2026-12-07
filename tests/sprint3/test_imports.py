import importlib


MODULES = (
    "optimization",
    "optimization.api_contract",
    "optimization.config",
    "optimization.constraints",
    "optimization.cost_calculator",
    "optimization.data_loader",
    "optimization.explainer",
    "optimization.forecast_adapter",
    "optimization.oracle",
    "optimization.scenario_generator",
    "optimization.schemas",
    "optimization.solver",
    "optimization.stochastic_solver",
    "optimization.tide_optimizer",
    "optimization.vessel_intake",
)


def test_sprint3_modules_import():
    for module_name in MODULES:
        assert importlib.import_module(module_name)
