from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from fakes import FakeMarketData

from rubit.market import HistoryService, MarketDataUnavailable

CLOSES = [(date(2026, month, 1), Decimal(month)) for month in range(1, 6)]


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 6, 1, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def market_data() -> FakeMarketData:
    market_data = FakeMarketData()
    market_data.histories["A"] = CLOSES
    return market_data


def test_reuses_a_history_until_it_expires(market_data: FakeMarketData) -> None:
    clock = Clock()
    service = HistoryService(market_data, ttl=timedelta(hours=1), clock=clock)
    assert service.get("A", date(2026, 1, 1)) == CLOSES
    assert service.get("A", date(2026, 4, 1)) == CLOSES[3:]
    assert len(market_data.history_calls) == 1
    clock.now += timedelta(hours=1)
    service.get("A", date(2026, 1, 1))
    assert len(market_data.history_calls) == 2


def test_fetches_again_for_an_earlier_start(market_data: FakeMarketData) -> None:
    service = HistoryService(market_data)
    service.get("A", date(2026, 3, 1))
    assert service.get("A", date(2026, 2, 1)) == CLOSES[1:]
    assert market_data.history_calls == [("A", date(2026, 3, 1)), ("A", date(2026, 2, 1))]


def test_an_empty_answer_is_not_cached(market_data: FakeMarketData) -> None:
    service = HistoryService(market_data)
    assert service.get("B", date(2026, 1, 1)) == []
    service.get("B", date(2026, 1, 1))
    assert len(market_data.history_calls) == 2


def test_outage(market_data: FakeMarketData) -> None:
    market_data.down = True
    with pytest.raises(MarketDataUnavailable):
        HistoryService(market_data).get("A", date(2026, 1, 1))
