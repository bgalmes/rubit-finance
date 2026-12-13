"""Scenarios for the future value of an asset, from how its price moved in the past.

Pure Python: no framework imports, so it can be tested in isolation.

The price is modelled as log-normal: its log-returns have the mean and volatility measured
on the history. The percentiles come from a Monte Carlo simulation, as monthly
contributions leave no closed formula. The random seed is fixed, so the same inputs give
the same result. These are statistics, not money: floats are used until the results are
rounded to cents.
"""

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise
from statistics import stdev

from rubit.domain.history import DailyPrices
from rubit.domain.portfolio import ZERO, round_cents

MIN_HISTORY = timedelta(days=365)
DAYS_PER_YEAR = 365.25
MONTHS_PER_YEAR = 12
MAX_ANNUAL_RETURN = 0.15
PATHS = 2000
SEED = 0
PERCENTILES = (0.10, 0.50, 0.90)


@dataclass(frozen=True, slots=True)
class ReturnStats:
    """Annualized mean and volatility of the log-returns."""

    mu: float
    sigma: float
    periods_per_year: float
    """Closes a year: about 252 for stocks, 365 for crypto."""
    since: date


@dataclass(frozen=True, slots=True)
class ProjectionPoint:
    month: int
    p10: Decimal
    p50: Decimal
    p90: Decimal
    contributed: Decimal
    """The starting value plus the contributions so far, without any growth."""


@dataclass(frozen=True, slots=True)
class Projection:
    measured_return: float
    """Median annual growth in the history: ``exp(mu) - 1``."""
    annual_return: float
    """The one used: ``measured_return``, capped."""
    capped: bool
    volatility: float
    points: list[ProjectionPoint]


def return_stats(prices: DailyPrices) -> ReturnStats | None:
    """``None`` when the history is shorter than a year."""
    closes = [(day, float(price)) for day, price in prices if price > ZERO]
    if len(closes) < 3:
        return None
    span = closes[-1][0] - closes[0][0]
    if span < MIN_HISTORY:
        return None
    returns = [math.log(after / before) for (_, before), (_, after) in pairwise(closes)]
    periods_per_year = len(returns) / (span.days / DAYS_PER_YEAR)
    return ReturnStats(
        mu=math.fsum(returns) / len(returns) * periods_per_year,
        sigma=stdev(returns) * math.sqrt(periods_per_year),
        periods_per_year=periods_per_year,
        since=closes[0][0],
    )


def _percentile(ordered: Sequence[float], fraction: float) -> float:
    """Linear interpolation between the closest ranks."""
    position = (len(ordered) - 1) * fraction
    low = math.floor(position)
    high = math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def _cents(value: float) -> Decimal:
    return round_cents(Decimal(value))


def project(
    start_value: Decimal,
    monthly: Decimal,
    years: int,
    stats: ReturnStats,
    *,
    cap: float = MAX_ANNUAL_RETURN,
    paths: int = PATHS,
    seed: int = SEED,
) -> Projection:
    """The 10th, 50th and 90th percentiles of the value, month by month.

    ``monthly`` is added at the end of each month.
    """
    measured = math.expm1(stats.mu)
    used = max(-cap, min(cap, measured))
    drift = math.log1p(used) / MONTHS_PER_YEAR
    spread = stats.sigma / math.sqrt(MONTHS_PER_YEAR)
    contribution = float(monthly)
    source = random.Random(seed)
    values = [float(start_value)] * paths
    today = round_cents(start_value)
    points = [ProjectionPoint(0, today, today, today, today)]
    for month in range(1, years * MONTHS_PER_YEAR + 1):
        values = [
            value * math.exp(drift + spread * source.gauss()) + contribution for value in values
        ]
        ordered = sorted(values)
        p10, p50, p90 = (_cents(_percentile(ordered, fraction)) for fraction in PERCENTILES)
        contributed = round_cents(start_value + monthly * month)
        points.append(ProjectionPoint(month, p10, p50, p90, contributed))
    return Projection(
        measured_return=measured,
        annual_return=used,
        capped=used != measured,
        volatility=stats.sigma,
        points=points,
    )
