"""How the value of one asset evolved, day by day, in EUR.

Pure Python: no framework imports, so it can be tested in isolation.

Prices are daily closes, oldest first. A day without a close (a weekend, a holiday) keeps
the last one before it, and so does a day without an exchange rate.
"""

import calendar
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from rubit.domain.orders import Position
from rubit.domain.portfolio import HUNDRED, MINOR_UNITS, ZERO, fx_symbol, round_cents

DailyPrices = Sequence[tuple[date, Decimal]]
"""``(day, price)`` pairs, oldest first."""

# Longer ranges are shown with one point per week.
DAILY_LIMIT = timedelta(days=731)


class HistoryRange(StrEnum):
    """The period of the value chart, ending today."""

    MONTH = "1m"
    HALF_YEAR = "6m"
    YEAR = "1y"
    YEAR_TO_DATE = "ytd"
    MAX = "max"


@dataclass(frozen=True, slots=True)
class ValuePoint:
    date: date
    value_eur: Decimal
    invested_eur: Decimal


def shift_months(day: date, months: int) -> date:
    """The same day ``months`` later (earlier when negative), or the month's last one."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return date(year, month + 1, min(day.day, last))


def range_start(range_: HistoryRange, first_order: date, today: date) -> date:
    """The first day of ``range_``, never before the first order."""
    match range_:
        case HistoryRange.MONTH:
            start = shift_months(today, -1)
        case HistoryRange.HALF_YEAR:
            start = shift_months(today, -6)
        case HistoryRange.YEAR:
            start = shift_months(today, -12)
        case HistoryRange.YEAR_TO_DATE:
            start = date(today.year, 1, 1)
        case HistoryRange.MAX:
            start = first_order
    return max(start, first_order)


def eur_closes(
    closes: DailyPrices, fx_closes: DailyPrices, currency: str
) -> list[tuple[date, Decimal]]:
    """``closes`` quoted in ``currency`` as EUR prices.

    ``fx_closes`` are the units of the major currency per 1 EUR (not needed for EUR). Days
    before the first rate are left out.
    """
    divisor = HUNDRED if currency in MINOR_UNITS else Decimal(1)
    if fx_symbol(currency) is None:
        return [(day, price / divisor) for day, price in closes]
    days = [day for day, _ in fx_closes]
    converted: list[tuple[date, Decimal]] = []
    for day, price in closes:
        index = bisect_right(days, day) - 1
        if index >= 0 and (rate := fx_closes[index][1]) > ZERO:
            converted.append((day, price / divisor / rate))
    return converted


def value_history(
    steps: Sequence[tuple[date, Position | None]],
    prices: DailyPrices,
    start: date,
    end: date,
) -> list[ValuePoint]:
    """One point per calendar day from ``start`` to ``end``.

    ``steps`` are the positions after each order date (see ``position_steps``) and
    ``prices`` are in EUR. Days on which shares are held but no price is known yet are left
    out; with no shares, the value and the invested amount are 0.
    """
    step_days = [day for day, _ in steps]
    price_days = [day for day, _ in prices]
    points: list[ValuePoint] = []
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        step = bisect_right(step_days, day) - 1
        position = steps[step][1] if step >= 0 else None
        if position is None:
            points.append(ValuePoint(day, round_cents(ZERO), round_cents(ZERO)))
            continue
        price = bisect_right(price_days, day) - 1
        if price >= 0:
            value = position.shares * prices[price][1]
            points.append(ValuePoint(day, round_cents(value), round_cents(position.cost_eur)))
    return points


def weekly(points: Sequence[ValuePoint]) -> list[ValuePoint]:
    """The first point and the last one of each week."""
    last_of_week = {point.date.isocalendar()[:2]: point for point in points}
    kept = list(last_of_week.values())
    if points and kept[0] != points[0]:
        kept.insert(0, points[0])
    return kept
