from sprint3.optimization.optimization.solver import create_scip_solver


def test_scip_backend_available():
    solver = create_scip_solver()
    assert solver.SolverVersion()


def test_integer_program_has_known_optimum():
    solver = create_scip_solver()
    x = solver.IntVar(0, solver.infinity(), "x")
    y = solver.IntVar(0, solver.infinity(), "y")
    solver.Add(2 * x + 3 * y <= 7)
    solver.Maximize(3 * x + 4 * y)

    status = solver.Solve()

    assert status == solver.OPTIMAL
    assert (round(x.solution_value()), round(y.solution_value())) == (2, 1)
    assert solver.Objective().Value() == 10
