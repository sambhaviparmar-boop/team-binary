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
    def __init__(self, target_name):
        self.target_name = target_name

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        sys.modules[module.__name__] = import_module(self.target_name)


class _LegacyModuleFinder(MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        parent, _, name = fullname.rpartition(".")
        if parent in {__name__, "optimization"} and name in _LEGACY_STEPS:
            canonical = f"{__name__}.{_LEGACY_STEPS[name]}.{name}"
            return spec_from_loader(fullname, _LegacyModuleLoader(canonical))
        if fullname.startswith("optimization."):
            relative_name = fullname.removeprefix("optimization.")
            if relative_name.split(".", 1)[0] in _LEGACY_STEPS.values():
                canonical = f"{__name__}.{relative_name}"
                return spec_from_loader(fullname, _LegacyModuleLoader(canonical))
        return None


_legacy_finder = _LegacyModuleFinder()
# Resolve legacy descendants before PathFinder can load the same source under
# a second name through the aliased parent package's canonical __path__.
sys.meta_path.insert(0, _legacy_finder)
