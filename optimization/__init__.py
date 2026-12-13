"""Sprint 3 maritime optimization interfaces and configuration support."""

from importlib import import_module
from importlib.abc import Loader, MetaPathFinder
from importlib.util import spec_from_loader
import sys

__all__ = ["__version__"]
__version__ = "0.1.0"

# External consumers still using the original flat imports receive the same
# module objects, without eagerly importing solvers or forecasting dependencies.
_LEGACY_STEPS = {
    "schemas": "cargo_request",
    "config": "reference_data",
    "data_loader": "reference_data",
    "constraints": "physical_feasibility",
    "vessel_intake": "physical_feasibility",
    "tide_optimizer": "transportation_alternatives",
    "transfer_optimizer": "transportation_alternatives",
    "forecast_adapter": "freight_forecasting",
    "published_forecast_adapter": "freight_forecasting",
    "cost_calculator": "cost_and_uncertainty",
    "scenario_generator": "cost_and_uncertainty",
    "solver": "optimization",
    "stochastic_solver": "optimization",
    "oracle": "independent_verification",
    "explainer": "final_recommendation",
    "api_contract": "final_recommendation",
    "baseline": "supporting_modules",
    "research_datasets": "supporting_modules",
    "run_repository": "supporting_modules",
}


class _LegacyModuleLoader(Loader):
    def create_module(self, spec):
        return None

    def exec_module(self, module):
        name = module.__name__.rsplit(".", 1)[1]
        target = import_module(f".{_LEGACY_STEPS[name]}.{name}", __name__)
        sys.modules[module.__name__] = target


class _LegacyModuleFinder(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        parent, _, name = fullname.rpartition(".")
        if parent == __name__ and name in _LEGACY_STEPS:
            return spec_from_loader(fullname, _LegacyModuleLoader())
        return None


_legacy_finder = _LegacyModuleFinder()
sys.meta_path.append(_legacy_finder)
