"""Проверка входных данных и точная арифметика задачи."""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, floor
from typing import Literal

Risk = Literal["expected", "worst"]
RISKS: tuple[Risk, ...] = ("expected", "worst")


class InputError(ValueError):
    """Ошибка параметров, которую можно показать пользователю."""


def integer(value, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        raise InputError(f"{label} должно быть целым числом от {minimum} до {maximum}.")
    return value


def number(value, label: str, minimum: int, maximum: int) -> Fraction:
    if type(value) not in (int, float):
        raise InputError(f"{label} должно быть числом.")
    try:
        # str сохраняет десятичный смысл параметра из JSON, например 0.1.
        result = Fraction(str(value))
    except ValueError as exc:
        raise InputError(f"{label} должно быть конечным числом.") from exc
    if not minimum <= result <= maximum:
        raise InputError(f"{label} должно быть от {minimum} до {maximum}.")
    return result


@dataclass(frozen=True)
class Demand:
    units: int
    probability: Fraction


@dataclass(frozen=True)
class Plan:
    lot: int
    safety: int
    reorder_point: int
    peak_stock: int
    order_spend: Fraction
    ordering: Fraction
    holding: Fraction
    shortage: Fraction
    expected_shortage: Fraction
    worst_shortage: int
    service: Fraction

    @property
    def total(self) -> Fraction:
        return self.ordering + self.holding + self.shortage

    @property
    def ranking(self) -> tuple[Fraction, int, int]:
        return self.total, self.lot, self.safety


@dataclass(frozen=True)
class Problem:
    annual_demand: int
    order_cost: Fraction
    holding_cost: Fraction
    shortage_weight: Fraction
    unit_price: Fraction
    budget: Fraction
    capacity: int
    demand: tuple[Demand, ...]

    @classmethod
    def from_dict(cls, data) -> "Problem":
        if not isinstance(data, dict):
            raise InputError("Параметры расчёта должны быть объектом JSON.")
        rows = data.get("lead_time_demand")
        if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
            raise InputError("Добавьте от 1 до 20 сценариев спроса.")
        distribution = []
        for i, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise InputError(f"Сценарий {i} должен быть объектом.")
            units = integer(row.get("units"), f"Спрос в сценарии {i}", 0, 100000)
            probability = number(row.get("probability"), f"Вероятность {i}", 0, 1)
            if probability == 0:
                raise InputError(f"Вероятность {i} должна быть больше нуля.")
            distribution.append(Demand(units, probability))
        if sum(row.probability for row in distribution) != 1:
            raise InputError("Сумма вероятностей должна равняться 1.")
        if len({row.units for row in distribution}) != len(distribution):
            raise InputError("Объедините сценарии с одинаковым спросом.")
        distribution.sort(key=lambda row: row.units)

        problem = cls(
            annual_demand=integer(data.get("annual_demand"), "Годовой спрос", 1, 10000000),
            order_cost=number(data.get("order_cost"), "Стоимость заказа", 1, 1000000),
            holding_cost=number(data.get("holding_cost"), "Стоимость хранения", 1, 1000000),
            shortage_weight=number(data.get("shortage_weight"), "Вес дефицита", 0, 1000000),
            unit_price=number(data.get("unit_price"), "Цена единицы", 1, 1000000),
            budget=number(data.get("order_budget"), "Бюджет на партию", 1, 1000000000),
            capacity=integer(data.get("capacity"), "Вместимость", 1, 10000),
            demand=tuple(distribution),
        )
        if problem.max_lot < 1:
            raise InputError("Нет допустимой партии. Проверьте бюджет, вместимость и разброс спроса.")
        return problem

    @property
    def mean_demand(self) -> Fraction:
        return sum((row.units * row.probability for row in self.demand), Fraction())

    @property
    def baseline(self) -> int:
        return ceil(self.mean_demand)

    @property
    def effective_capacity(self) -> int:
        return self.capacity - (self.baseline - self.demand[0].units)

    @property
    def max_lot(self) -> int:
        return min(self.effective_capacity, floor(self.budget / self.unit_price), self.annual_demand)

    @property
    def order_factor(self) -> Fraction:
        return self.order_cost * self.annual_demand

    def net_demand(self, safety: int) -> tuple[Fraction, int, Fraction]:
        threshold = self.baseline + safety
        tail = tuple(row for row in self.demand if row.units > threshold)
        expected = sum(((row.units - threshold) * row.probability for row in tail), Fraction())
        worst = max(self.demand[-1].units - threshold, 0)
        service = 1 - sum((row.probability for row in tail), Fraction())
        return expected, worst, service

    def shortage_cost(self, risk: Risk, expected: Fraction, worst: int) -> Fraction:
        return self.shortage_weight * (expected if risk == "expected" else worst)

    def plan(self, lot: int, safety: int, risk: Risk) -> Plan:
        if not 1 <= lot <= self.max_lot or not 0 <= safety <= self.effective_capacity - lot:
            raise ValueError("Недопустимый размер партии или страхового запаса.")
        expected, worst, service = self.net_demand(safety)
        return Plan(
            lot=lot,
            safety=safety,
            reorder_point=self.baseline + safety,
            peak_stock=lot + self.baseline + safety - self.demand[0].units,
            order_spend=self.unit_price * lot,
            ordering=self.order_factor / lot,
            holding=self.holding_cost * (Fraction(lot, 2) + safety),
            shortage=self.shortage_cost(risk, expected, worst),
            expected_shortage=expected,
            worst_shortage=worst,
            service=service,
        )
