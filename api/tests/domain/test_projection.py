import math
from datetime import date, timedelta
from decimal import Decimal

import pytest

from rubit.domain import ReturnStats, project, return_stats

D = Decimal


def growing(annual: float, days: int = 1461) -> list[tuple[date, Decimal]]:
    """A price growing steadily at ``annual`` a year, with a close every day."""
    start = date(2022, 1, 1)
    daily = math.log1p(annual) / 365.25
    return [(start + timedelta(days=n), D(100 * math.exp(daily * n))) for n in range(days + 1)]


def stats(mu: float, sigma: float) -> ReturnStats:
    return ReturnStats(mu=mu, sigma=sigma, periods_per_year=252, since=date(2020, 1, 1))


class TestReturnStats:
    def test_steady_growth(self) -> None:
        found = return_stats(growing(0.08))
        assert found is not None
        assert math.expm1(found.mu) == pytest.approx(0.08)
        assert found.sigma == pytest.approx(0, abs=1e-9)
        assert found.periods_per_year == pytest.approx(365.25)
        assert found.since == date(2022, 1, 1)

    def test_volatility_is_annualized(self) -> None:
        start = date(2024, 1, 1)
        prices = [(start + timedelta(days=n), D(100 + n % 2)) for n in range(732)]
        found = return_stats(prices)
        assert found is not None
        assert found.sigma == pytest.approx(math.log(1.01) * math.sqrt(365.25), rel=0.01)

    @pytest.mark.parametrize("days", [0, 1, 364])
    def test_needs_a_year(self, days: int) -> None:
        assert return_stats(growing(0.08, days)) is None


class TestProject:
    def test_without_volatility_it_compounds(self) -> None:
        result = project(D(1000), D(0), 2, stats(math.log(1.1), 0))
        assert len(result.points) == 25
        first, last = result.points[0], result.points[-1]
        assert first.p10 == first.p50 == first.p90 == first.contributed == D(1000)
        assert last.p10 == last.p50 == last.p90 == D("1210.00")
        assert last.contributed == D("1000.00")
        assert not result.capped

    @pytest.mark.parametrize(("measured", "used"), [(0.6, 0.15), (-0.4, -0.15)])
    def test_caps_extreme_returns(self, measured: float, used: float) -> None:
        result = project(D(1000), D(0), 1, stats(math.log1p(measured), 0))
        assert result.capped
        assert result.measured_return == pytest.approx(measured)
        assert result.annual_return == used
        assert float(result.points[-1].p50) == pytest.approx(1000 * (1 + used), abs=0.01)

    def test_percentiles_match_the_log_normal_without_contributions(self) -> None:
        mu, sigma, years = 0.05, 0.2, 10
        last = project(D(1000), D(0), years, stats(mu, sigma)).points[-1]
        z = 1.2815515655  # the 90th percentile of the standard normal
        for found, score in ((last.p10, -z), (last.p50, 0), (last.p90, z)):
            expected = 1000 * math.exp(mu * years + score * sigma * math.sqrt(years))
            assert float(found) == pytest.approx(expected, rel=0.08)

    def test_contributions(self) -> None:
        result = project(D(1000), D(100), 1, stats(0, 0.3))
        assert result.points[1].contributed == D("1100.00")
        assert result.points[-1].contributed == D("2200.00")
        assert all(p.p10 <= p.p50 <= p.p90 for p in result.points)

    def test_same_inputs_give_the_same_result(self) -> None:
        inputs = stats(0.05, 0.2)
        assert project(D(1000), D(50), 5, inputs) == project(D(1000), D(50), 5, inputs)
