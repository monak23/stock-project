import json
import random
import unittest
from pathlib import Path

from app.model import InputError, Problem, RISKS
from app.optimization import ReducedProblem, broken_lines, lagrange

DEMO = json.loads((Path(__file__).resolve().parents[1] / "data/demo.json").read_text())


def exhaustive(problem, risk):
    return min(
        (
            problem.plan(lot, safety, risk)
            for lot in range(1, problem.max_lot + 1)
            for safety in range(problem.effective_capacity - lot + 1)
        ),
        key=lambda plan: plan.ranking,
    )


class OptimizationTests(unittest.TestCase):
    def assert_solvers_match(self, problem, risk):
        task = ReducedProblem(problem, risk)
        reference = exhaustive(problem, risk)
        for solver in (broken_lines, lagrange):
            with self.subTest(solver=solver.__name__, risk=risk):
                self.assertEqual(solver(task).plan, reference)
        return reference

    def test_teaching_scenario_against_full_enumeration(self):
        problem = Problem.from_dict(DEMO)
        expected = self.assert_solvers_match(problem, "expected")
        worst = self.assert_solvers_match(problem, "worst")
        self.assertEqual((expected.lot, expected.safety, expected.reorder_point), (77, 10, 40))
        self.assertEqual((worst.lot, worst.safety, worst.reorder_point), (70, 20, 50))
        self.assertEqual(worst.peak_stock, problem.capacity)

    def test_three_lot_hand_calculation(self):
        problem = Problem.from_dict({
            "annual_demand": 4,
            "order_cost": 3,
            "holding_cost": 2,
            "shortage_weight": 8,
            "unit_price": 3,
            "order_budget": 12,
            "capacity": 4,
            "lead_time_demand": [
                {"units": 1, "probability": 0.5},
                {"units": 3, "probability": 0.5},
            ],
        })
        plan = self.assert_solvers_match(problem, "expected")
        self.assertEqual((plan.lot, plan.safety, plan.reorder_point, plan.total), (2, 1, 3, 10))

    def test_only_one_lot_and_no_room_for_safety(self):
        problem = Problem.from_dict(dict(DEMO, capacity=21))
        for risk in RISKS:
            plan = self.assert_solvers_match(problem, risk)
            self.assertEqual((plan.lot, plan.safety, plan.peak_stock), (1, 0, 21))

    def test_no_shortage_weight_and_tied_reserve_choices(self):
        for weight in (0, 12, 40, 120):
            problem = Problem.from_dict(dict(DEMO, order_budget=300, shortage_weight=weight))
            for risk in RISKS:
                self.assert_solvers_match(problem, risk)

    def test_bad_probability_or_infeasible_capacity(self):
        bad_rows = [{"units": 10, "probability": 0.8}]
        for bad in (dict(DEMO, lead_time_demand=bad_rows), dict(DEMO, capacity=20)):
            with self.assertRaises(InputError):
                Problem.from_dict(bad)

    def test_small_random_models_match_the_independent_oracle(self):
        generator = random.Random(192)
        for _ in range(36):
            problem = Problem.from_dict(dict(
                DEMO,
                annual_demand=generator.randint(5, 28),
                capacity=generator.randint(22, 38),
                order_cost=generator.randint(1, 80),
                holding_cost=generator.randint(1, 30),
                shortage_weight=generator.randint(0, 180),
                order_budget=50 * generator.randint(1, 20),
            ))
            for risk in RISKS:
                self.assert_solvers_match(problem, risk)
