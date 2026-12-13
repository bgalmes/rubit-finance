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
        self.closes: dict[tuple[str, date], Decimal] = {}
        self.histories: dict[str, list[tuple[date, Decimal]]] = {}
        self.history_calls: list[tuple[str, date]] = []
        self.isins: dict[str, list[str]] = {}
        """What a search by ISIN returns."""
        self.broken: set[str] = set()
        """Symbols whose quote fails, taking the whole request with it."""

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
        if query in self.isins:
            return [self.assets[symbol] for symbol in self.isins[query]]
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
        if self.broken.intersection(symbols):
            raise MarketDataUnavailable("broken")
        return {symbol: self.prices[symbol] for symbol in symbols if symbol in self.prices}

    def history(self, symbol: str, start: date) -> list[tuple[date, Decimal]]:
        if self.down:
            raise MarketDataUnavailable("down")
        self.history_calls.append((symbol, start))
        return [(day, price) for day, price in self.histories.get(symbol, []) if day >= start]

    def fx_rate(self, currency: str, on: date) -> Decimal | None:
        if self.down:
            raise MarketDataUnavailable("down")
        if currency == "EUR":
            return Decimal(1)
        return self.fx_rates.get((currency, on))

    def close(self, symbol: str, on: date) -> Decimal | None:
        if self.down:
            raise MarketDataUnavailable("down")
        return self.closes.get((symbol, on))


class FakeListingFinder:
    """An in-memory ``ListingFinder``."""

    def __init__(self) -> None:
        self.found: dict[str, list[str]] = {}
        self.calls: list[list[str]] = []

    def listings(self, isins: Sequence[str]) -> dict[str, list[str]]:
        self.calls.append(list(isins))
        return {isin: self.found[isin] for isin in isins if isin in self.found}
