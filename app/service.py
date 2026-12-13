"""Общий контракт расчёта для командной строки и веб-интерфейса."""

from math import ceil

from .model import InputError, Plan, Problem, RISKS
from .optimization import METHODS, ReducedProblem


def plan_result(plan: Plan, problem: Problem) -> dict:
    return {
        "lot": plan.lot,
        "safety": plan.safety,
        "reorder_point": plan.reorder_point,
        "peak_stock": plan.peak_stock,
        "ordering_cost": round(float(plan.ordering), 6),
        "holding_cost": round(float(plan.holding), 6),
        "shortage_cost": round(float(plan.shortage), 6),
        "total_cost": round(float(plan.total), 6),
        "expected_shortage": float(plan.expected_shortage),
        "worst_shortage": plan.worst_shortage,
        "cycle_service": float(plan.service),
        "order_spend": float(plan.order_spend),
        "checks": {
            "warehouse_capacity": plan.peak_stock <= problem.capacity,
            "order_budget": plan.order_spend <= problem.budget,
            "lot_bounds": 1 <= plan.lot <= problem.annual_demand,
            "nonnegative_safety": plan.safety >= 0,
        },
    }


def solve(data, method: str = "compare") -> dict:
    if not isinstance(method, str) or method not in ("compare", *METHODS):
        raise InputError("Выберите compare, broken-lines или lagrange.")
    problem = Problem.from_dict(data)
    methods = METHODS if method == "compare" else {method: METHODS[method]}
    results = {}
    points = {}
    for risk in RISKS:
        task = ReducedProblem(problem, risk)
        runs = {name: optimizer(task) for name, optimizer in methods.items()}
        selected = next(iter(runs.values())).plan
        matches = all(run.plan == selected for run in runs.values()) if len(runs) > 1 else None
        if matches is False:
            raise RuntimeError("Решатели вернули разные стратегии.")
        results[risk] = {
            "plan": plan_result(selected, problem),
            "methods_agree": matches,
            "log": {
                name: {
                    "evaluations": run.evaluations,
                    "iterations": run.iterations,
                    "milliseconds": round(run.milliseconds, 3),
                }
                for name, run in runs.items()
            },
        }
        step = max(1, ceil((task.max_lot - 1) / 80))
        lots = sorted({*range(1, task.max_lot + 1, step), *task.lot_knots(), selected.lot})
        points[risk] = [{"lot": lot, "cost": round(float(task.plan(lot).total), 6)} for lot in lots]

    return {
        "method": method,
        "mean_lead_time_demand": float(problem.mean_demand),
        "baseline_reorder_point": problem.baseline,
        "max_feasible_lot": problem.max_lot,
        "capacity": problem.capacity,
        "scenarios": results,
        "cost_curves": points,
    }
