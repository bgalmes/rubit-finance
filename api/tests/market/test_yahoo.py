from decimal import Decimal
from typing import Any

import pytest

from rubit.domain import AssetType, Quote
from rubit.market import MarketDataUnavailable, yahoo
from rubit.market.yahoo import YahooMarketData, parse_search_results, to_decimal


class TestParseSearchResults:
    def test_keeps_holdable_types(self) -> None:
        raw: list[dict[str, Any]] = [
            {
                "symbol": "AAPL",
                "longname": "Apple Inc.",
                "quoteType": "EQUITY",
                "exchDisp": "NASDAQ",
            },
            {"symbol": "SAAPL=F", "shortname": "Apple futures", "quoteType": "FUTURE"},
            {
                "symbol": "VOO",
                "shortname": "Vanguard S&P 500",
                "quoteType": "ETF",
                "exchange": "PCX",
            },
            {"symbol": "0P0000IKFS.F", "quoteType": "MUTUALFUND"},
            {
                "symbol": "BTC-EUR",
                "longname": None,
                "shortname": "Bitcoin EUR",
                "quoteType": "CRYPTOCURRENCY",
            },
            {"quoteType": "EQUITY", "longname": "No symbol"},
        ]
        assert [(m.symbol, m.name, m.exchange, m.type) for m in parse_search_results(raw)] == [
            ("AAPL", "Apple Inc.", "NASDAQ", AssetType.EQUITY),
            ("VOO", "Vanguard S&P 500", "PCX", AssetType.ETF),
            ("0P0000IKFS.F", "0P0000IKFS.F", "", AssetType.MUTUALFUND),
            ("BTC-EUR", "Bitcoin EUR", "", AssetType.CRYPTOCURRENCY),
        ]

    def test_limit(self) -> None:
        raw = [{"symbol": f"S{i}", "quoteType": "EQUITY"} for i in range(5)]
        assert len(parse_search_results(raw, limit=3)) == 3


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1.5, Decimal("1.5")),
        (2, Decimal("2")),
        (338.6499938964844, Decimal("338.65")),
        (1.0761945247650146, Decimal("1.076195")),
        (0.0000123456789, Decimal("0.00001234568")),
        (44534.30078125, Decimal("44534.30")),
        (None, None),
        (float("nan"), None),
        (float("inf"), None),
        (True, None),
        ("1.5", None),
    ],
)
def test_to_decimal(value: object, expected: Decimal | None) -> None:
    assert to_decimal(value) == expected


class FakeSearch:
    def __init__(self, query: str, **kwargs: Any) -> None:
        if query == "boom":
            raise ConnectionError("offline")
        self.quotes = [{"symbol": query.upper(), "longname": query, "quoteType": "EQUITY"}]


class FakeFastInfo:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    @property
    def currency(self) -> Any:
        if self.symbol == "OFFLINE":
            raise ConnectionError("offline")
        if self.symbol == "UNKNOWN":
            raise KeyError("currency")
        return None if self.symbol == "NOCURRENCY" else "USD"

    @property
    def last_price(self) -> Any:
        return None if self.symbol == "NOPRICE" else 10.25

    @property
    def previous_close(self) -> Any:
        return 10.0


class FakeTicker:
    def __init__(self, symbol: str) -> None:
        self.fast_info = FakeFastInfo(symbol)


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(yahoo.yf, "Search", FakeSearch)
    monkeypatch.setattr(yahoo.yf, "Ticker", FakeTicker)


def test_search() -> None:
    assert [m.symbol for m in YahooMarketData().search("aapl")] == ["AAPL"]


def test_search_unavailable() -> None:
    with pytest.raises(MarketDataUnavailable):
        YahooMarketData().search("boom")


def test_quotes() -> None:
    result = YahooMarketData().quotes(["AAPL", "UNKNOWN", "NOPRICE", "NOCURRENCY", "AAPL"])
    assert result == {"AAPL": Quote("AAPL", "USD", Decimal("10.25"), Decimal("10.0"))}


def test_quotes_empty() -> None:
    assert YahooMarketData().quotes([]) == {}


def test_quotes_unavailable() -> None:
    with pytest.raises(MarketDataUnavailable):
        YahooMarketData().quotes(["AAPL", "OFFLINE"])
