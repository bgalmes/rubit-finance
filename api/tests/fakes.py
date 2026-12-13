"""Test doubles shared by the test packages."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from rubit.domain import AssetType, Quote
from rubit.market import AssetMatch, MarketDataUnavailable


class FakeMarketData:
    """An in-memory ``MarketDataProvider``. Set ``down`` to simulate an outage."""

    def __init__(self) -> None:
        self.assets: dict[str, AssetMatch] = {}
        self.prices: dict[str, Quote] = {}
        self.down = False
        self.quote_calls: list[list[str]] = []
        self.fx_rates: dict[tuple[str, date], Decimal] = {}

    def add(
        self,
        symbol: str,
        name: str,
        currency: str,
        price: str,
        previous_close: str | None = None,
        type: AssetType = AssetType.EQUITY,
        exchange: str = "NASDAQ",
    ) -> None:
        self.assets[symbol] = AssetMatch(symbol=symbol, name=name, exchange=exchange, type=type)
        self.set_price(symbol, currency, price, previous_close)

    def set_price(
        self, symbol: str, currency: str, price: str, previous_close: str | None = None
    ) -> None:
        previous = None if previous_close is None else Decimal(previous_close)
        self.prices[symbol] = Quote(symbol, currency, Decimal(price), previous)

    def search(self, query: str) -> list[AssetMatch]:
        if self.down:
            raise MarketDataUnavailable("down")
        needle = query.lower()
        return [
            match
            for match in self.assets.values()
            if needle in match.symbol.lower() or needle in match.name.lower()
        ]

    def quotes(self, symbols: Sequence[str]) -> dict[str, Quote]:
        if self.down:
            raise MarketDataUnavailable("down")
        self.quote_calls.append(list(symbols))
        return {symbol: self.prices[symbol] for symbol in symbols if symbol in self.prices}

    def fx_rate(self, currency: str, on: date) -> Decimal | None:
        if self.down:
            raise MarketDataUnavailable("down")
        if currency == "EUR":
            return Decimal(1)
        return self.fx_rates.get((currency, on))
