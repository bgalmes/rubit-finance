from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fakes import FakeMarketData
from sqlmodel import Session

from rubit.domain import Quote
from rubit.market import PriceService
from rubit.persistence import PriceRepository, create_db_engine

START = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def prices(tmp_path: Path) -> Iterator[PriceRepository]:
    engine = create_db_engine(tmp_path / "rubit.db")
    with Session(engine) as session:
        yield PriceRepository(session)
    engine.dispose()


@pytest.fixture
def market_data() -> FakeMarketData:
    fake = FakeMarketData()
    fake.set_price("AAPL", "USD", "200", "190")
    fake.set_price("EURUSD=X", "USD", "1.1", "1.1")
    return fake


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def service(market_data: FakeMarketData, clock: Clock) -> PriceService:
    return PriceService(market_data, ttl=timedelta(minutes=15), clock=clock)


def test_fetches_and_stores(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository
) -> None:
    result = service.get_quotes(["AAPL", "EURUSD=X", "AAPL"], prices)
    assert market_data.quote_calls == [["AAPL", "EURUSD=X"]]
    assert result["AAPL"].quote == Quote("AAPL", "USD", Decimal("200"), Decimal("190"))
    assert result["AAPL"].fetched_at == START
    assert not result["AAPL"].stale
    stored = {record.symbol: record for record in prices.get_many(["AAPL", "EURUSD=X"])}
    assert stored["AAPL"].price == Decimal("200")
    assert stored["AAPL"].previous_close == Decimal("190")


def test_reuses_quotes_within_ttl(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository, clock: Clock
) -> None:
    service.get_quotes(["AAPL"], prices)
    clock.now = START + timedelta(minutes=14)
    service.get_quotes(["AAPL", "EURUSD=X"], prices)
    assert market_data.quote_calls == [["AAPL"], ["EURUSD=X"]]


def test_refetches_after_ttl(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository, clock: Clock
) -> None:
    service.get_quotes(["AAPL"], prices)
    market_data.set_price("AAPL", "USD", "210", "200")
    clock.now = START + timedelta(minutes=15)
    result = service.get_quotes(["AAPL"], prices)
    assert len(market_data.quote_calls) == 2
    assert result["AAPL"].quote.price == Decimal("210")
    assert result["AAPL"].fetched_at == clock.now
    # The stored price is updated in place.
    assert [record.price for record in prices.get_many(["AAPL"])] == [Decimal("210")]


def test_falls_back_to_last_known_when_unavailable(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository, clock: Clock
) -> None:
    service.get_quotes(["AAPL"], prices)
    market_data.down = True
    clock.now = START + timedelta(hours=2)
    result = service.get_quotes(["AAPL", "EURUSD=X"], prices)
    assert result["AAPL"].stale
    assert result["AAPL"].fetched_at == START
    assert result["AAPL"].quote.price == Decimal("200")
    assert "EURUSD=X" not in result  # never fetched, nothing to fall back on


def test_unknown_symbols_are_left_out(service: PriceService, prices: PriceRepository) -> None:
    assert service.get_quotes(["NOPE"], prices) == {}


def test_no_symbols(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository
) -> None:
    assert service.get_quotes([], prices) == {}
    assert market_data.quote_calls == []


def test_fetch(
    service: PriceService, market_data: FakeMarketData, prices: PriceRepository, clock: Clock
) -> None:
    assert service.fetch("AAPL", prices) == Quote("AAPL", "USD", Decimal("200"), Decimal("190"))
    assert service.fetch("NOPE", prices) is None
    # A fetched quote is cached too.
    service.get_quotes(["AAPL"], prices)
    assert market_data.quote_calls == [["AAPL"], ["NOPE"]]
