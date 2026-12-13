from datetime import date
from decimal import Decimal

from rubit.domain import (
    HistoryRange,
    Position,
    ValuePoint,
    eur_closes,
    range_start,
    shift_months,
    value_history,
    weekly,
)

D = Decimal


def day(text: str) -> date:
    return date.fromisoformat(text)


def position(shares: str, cost: str) -> Position:
    return Position("A", D(shares), D(cost), D(cost))


class TestEurCloses:
    def test_eur_needs_no_rate(self) -> None:
        closes = [(day("2026-01-05"), D("10"))]
        assert eur_closes(closes, [], "EUR") == closes

    def test_converts_with_the_last_rate_of_each_day(self) -> None:
        closes = [(day(d), D("12")) for d in ("2026-01-05", "2026-01-06", "2026-01-07")]
        rates = [(day("2026-01-05"), D("1.2")), (day("2026-01-07"), D("1.5"))]
        assert [price for _, price in eur_closes(closes, rates, "USD")] == [D(10), D(10), D(8)]

    def test_pence_are_hundredths_of_a_pound(self) -> None:
        converted = eur_closes(
            [(day("2026-01-05"), D("400"))], [(day("2026-01-02"), D("0.8"))], "GBp"
        )
        assert converted == [(day("2026-01-05"), D(5))]

    def test_days_before_the_first_rate_are_left_out(self) -> None:
        closes = [(day("2026-01-05"), D("12"))]
        assert eur_closes(closes, [(day("2026-01-06"), D("1.2"))], "USD") == []


class TestValueHistory:
    def test_follows_orders_and_prices_day_by_day(self) -> None:
        steps = [
            (day("2026-01-02"), position("10", "100")),
            (day("2026-01-05"), None),
            (day("2026-01-06"), position("1", "20")),
        ]
        prices = [
            (day("2026-01-02"), D("11")),  # a Friday: the weekend keeps its close
            (day("2026-01-05"), D("12")),
            (day("2026-01-06"), D("21")),
        ]
        points = value_history(steps, prices, day("2026-01-02"), day("2026-01-07"))
        assert [(p.date.day, p.value_eur, p.invested_eur) for p in points] == [
            (2, D("110.00"), D("100.00")),
            (3, D("110.00"), D("100.00")),
            (4, D("110.00"), D("100.00")),
            (5, D("0.00"), D("0.00")),
            (6, D("21.00"), D("20.00")),
            (7, D("21.00"), D("20.00")),
        ]

    def test_days_without_a_known_price_are_left_out(self) -> None:
        steps = [(day("2026-01-02"), position("1", "10"))]
        points = value_history(
            steps, [(day("2026-01-04"), D("9"))], day("2026-01-02"), day("2026-01-05")
        )
        assert [p.date.day for p in points] == [4, 5]


class TestRanges:
    def test_starts(self) -> None:
        today = day("2026-03-31")
        first = day("2020-05-01")
        assert {r: range_start(r, first, today) for r in HistoryRange} == {
            HistoryRange.MONTH: day("2026-02-28"),
            HistoryRange.HALF_YEAR: day("2025-09-30"),
            HistoryRange.YEAR: day("2025-03-31"),
            HistoryRange.YEAR_TO_DATE: day("2026-01-01"),
            HistoryRange.MAX: first,
        }

    def test_never_before_the_first_order(self) -> None:
        first = day("2026-03-20")
        for range_ in HistoryRange:
            assert range_start(range_, first, day("2026-03-31")) == first

    def test_shift_months_forward(self) -> None:
        assert shift_months(day("2026-11-30"), 3) == day("2027-02-28")

    def test_weekly_keeps_the_first_point_and_the_last_of_each_week(self) -> None:
        # 2026-01-01 is a Thursday.
        points = [ValuePoint(date(2026, 1, n), D(n), D(0)) for n in range(1, 14)]
        assert [p.date.day for p in weekly(points)] == [1, 4, 11, 13]

    def test_weekly_of_nothing(self) -> None:
        assert weekly([]) == []
