import sys


def main() -> int:
    try:
        from ortools.linear_solver import pywraplp
        from sprint3.optimization.cargo_request.schemas import CargoRequest
        from sprint3.optimization.final_recommendation.api_contract import RecommendationResponse
        from sprint3.optimization.optimization.solver import solve_deterministic
        from sprint3.optimization.optimization.stochastic_solver import solve_stochastic
        from sprint3.optimization.reference_data.config import load_port_constraints, load_vessel_specs
    except ImportError as error:
        print(f"Sprint 3 import failed: {error}", file=sys.stderr)
        return 1

    for entry_point in (
        CargoRequest, RecommendationResponse, solve_deterministic,
        solve_stochastic, load_port_constraints, load_vessel_specs,
    ):
        print(f"Available: {entry_point.__name__}")

    solver = pywraplp.Solver.CreateSolver("SCIP")
    if solver is None:
        print("SCIP is unavailable.", file=sys.stderr)
        return 1

    print(solver.SolverVersion())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
