"""Два точных решателя на целочисленной сетке."""

from dataclasses import dataclass
from fractions import Fraction
from heapq import heappop, heappush
from math import floor, isqrt
from time import perf_counter

from .model import Plan, Problem, Risk


@dataclass(frozen=True)
class Search:
    plan: Plan
    evaluations: int
    iterations: int
    milliseconds: float


class ReducedProblem:
    """Минимизация по запасу при фиксированном размере партии."""

    def __init__(self, problem: Problem, risk: Risk):
        self.problem = problem
        self.risk = risk
        self.safety_knots = sorted({0, *(max(row.units - problem.baseline, 0) for row in problem.demand)})
        self.uncapped_safety = min(self.safety_knots, key=self.safety_cost)
        self.max_lot = problem.max_lot

    def safety_cost(self, safety: int) -> Fraction:
        expected, worst, _ = self.problem.net_demand(safety)
        return self.problem.holding_cost * safety + self.problem.shortage_cost(self.risk, expected, worst)

    def plan(self, lot: int) -> Plan:
        safe = min(self.uncapped_safety, self.problem.effective_capacity - lot)
        return self.problem.plan(lot, safe, self.risk)

    def lot_knots(self) -> list[int]:
        capacity = self.problem.effective_capacity
        knots = {1, self.max_lot}
        for level in self.safety_knots:
            lot = capacity - level
            if level <= self.uncapped_safety and 1 < lot < self.max_lot:
                knots.add(lot)
        return sorted(knots)


def broken_lines(task: ReducedProblem) -> Search:
    """Метод ломаных с нижними оценками на целочисленных интервалах."""
    started = perf_counter()
    first = task.plan(1)
    if task.max_lot == 1:
        return Search(first, 1, 0, (perf_counter() - started) * 1000)

    last = task.plan(task.max_lot)
    best = min(first, last, key=lambda plan: plan.ranking)
    evaluations = 2
    iterations = 0
    queue = []

    def queue_interval(left: Plan, right: Plan) -> None:
        low, high = left.lot + 1, right.lot - 1
        if low > high:
            return

        model = task.problem
        bound = max(model.order_factor / (left.lot ** 2), model.holding_cost / 2 + model.shortage_weight)
        intersection = (left.lot + right.lot + (left.total - right.total) / bound) / 2

        def lower_line(lot: int) -> Fraction:
            return max(
                left.total - bound * (lot - left.lot),
                right.total - bound * (right.lot - lot),
            )

        center = floor(intersection)
        neighbors = {min(high, max(low, center)), min(high, max(low, center + 1))}
        estimate, lot = min((lower_line(lot), lot) for lot in neighbors)
        if estimate <= best.total:
            heappush(queue, (estimate, left.lot, lot, left, right))

    queue_interval(first, last)
    while queue and queue[0][0] <= best.total:
        _, _, lot, left, right = heappop(queue)
        current = task.plan(lot)
        evaluations += 1
        iterations += 1
        best = min(best, current, key=lambda plan: plan.ranking)
        queue_interval(left, current)
        queue_interval(current, right)
    return Search(best, evaluations, iterations, (perf_counter() - started) * 1000)


def lagrange(task: ReducedProblem) -> Search:
    """Проверка стационарных точек и активных границ на каждом участке."""
    started = perf_counter()
    model = task.problem
    knots = task.lot_knots()
    candidates = set(knots)

    for left, right in zip(knots, knots[1:]):
        left_safety = min(task.uncapped_safety, model.effective_capacity - left)
        right_safety = min(task.uncapped_safety, model.effective_capacity - right)
        change = task.safety_cost(right_safety) - task.safety_cost(left_safety)
        linear_part = model.holding_cost / 2 + change / (right - left)
        if linear_part > 0:
            # floor(sqrt(a/b)) без перехода к float на целочисленной границе.
            root = isqrt(floor(model.order_factor / linear_part))
            for neighbor in (root, root + 1):
                candidates.add(max(left, min(right, neighbor)))

    best = min((task.plan(lot) for lot in candidates), key=lambda plan: plan.ranking)
    return Search(best, len(candidates), len(knots) - 1, (perf_counter() - started) * 1000)


METHODS = {"broken-lines": broken_lines, "lagrange": lagrange}
