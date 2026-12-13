# pandas and yfinance ship without type information.
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false
from datetime import date
from decimal import Decimal
from inspect import signature
from typing import Any

import pandas as pd
import pytest
from yfinance.exceptions import YFPricesMissingError
from yfinance.scrapers.history import PriceHistory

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


FX_CLOSES = {
    "EURUSD=X": {"2026-03-05": 1.0761945247650146, "2026-03-06": 1.08, "2026-03-09": 1.09},
    "EURGBP=X": {"2026-03-05": 0.85},
}


class FakeTicker:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol
        self.fast_info = FakeFastInfo(symbol)

    def history(
        self, start: date, end: date | None, auto_adjust: bool, raise_errors: bool
    ) -> pd.DataFrame:
        if self.symbol == "HIDDEN":  # yfinance hides the failure unless told not to
            if raise_errors:
                raise ConnectionError("offline")
            return pd.DataFrame()
        if self.symbol == "EURJPY=X":
            raise ConnectionError("offline")
        if self.symbol == "EURCHF=X":
            raise YFPricesMissingError(self.symbol, "")
        closes = {
            pd.Timestamp(day, tz="Europe/London"): close
            for day, close in FX_CLOSES.get(self.symbol, {}).items()
            if start <= date.fromisoformat(day) and (end is None or date.fromisoformat(day) < end)
        }
        if not closes:
            return pd.DataFrame()
        return pd.DataFrame({"Close": list(closes.values())}, index=list(closes))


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


class TestFxRate:
    def test_eur_needs_no_lookup(self) -> None:
        assert YahooMarketData().fx_rate("EUR", date(2026, 3, 7)) == Decimal(1)

    def test_close_of_the_day(self) -> None:
        assert YahooMarketData().fx_rate("USD", date(2026, 3, 5)) == Decimal("1.076195")

    def test_weekend_uses_the_last_close(self) -> None:
        assert YahooMarketData().fx_rate("USD", date(2026, 3, 8)) == Decimal("1.08")

    def test_minor_unit_uses_major_pair(self) -> None:
        assert YahooMarketData().fx_rate("GBp", date(2026, 3, 5)) == Decimal("0.85")

    def test_no_data(self) -> None:
        assert YahooMarketData().fx_rate("USD", date(2020, 1, 1)) is None
        assert YahooMarketData().fx_rate("CHF", date(2026, 3, 5)) is None

    def test_unavailable(self) -> None:
        with pytest.raises(MarketDataUnavailable):
            YahooMarketData().fx_rate("JPY", date(2026, 3, 5))


def test_close_uses_the_last_day_up_to_the_date() -> None:
    assert YahooMarketData().close("EURUSD=X", date(2026, 3, 8)) == Decimal("1.08")
    assert YahooMarketData().close("EURUSD=X", date(2020, 1, 1)) is None


def test_history() -> None:
    assert YahooMarketData().history("EURUSD=X", date(2026, 3, 6)) == [
        (date(2026, 3, 6), Decimal("1.08")),
        (date(2026, 3, 9), Decimal("1.09")),
    ]


def test_history_without_prices() -> None:
    assert YahooMarketData().history("EURCHF=X", date(2026, 3, 6)) == []
    assert YahooMarketData().history("UNKNOWN", date(2026, 3, 6)) == []


def test_history_unavailable() -> None:
    with pytest.raises(MarketDataUnavailable):
        YahooMarketData().history("EURJPY=X", date(2026, 3, 6))


def test_history_asks_yfinance_for_its_errors() -> None:
    with pytest.raises(MarketDataUnavailable):
        YahooMarketData().history("HIDDEN", date(2026, 3, 6))


def test_yfinance_still_takes_raise_errors() -> None:
    # Deprecated: without it, an outage would read as an asset with no history.
    assert "raise_errors" in signature(PriceHistory.history).parameters
