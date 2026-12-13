"""The market data interface the rest of the app depends on."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from rubit.domain import AssetType, Quote


@dataclass(frozen=True, slots=True)
class AssetMatch:
    """A search result."""

    symbol: str
    name: str
    exchange: str
    type: AssetType


class MarketDataUnavailable(Exception):
    """The market data source couldn't be reached."""


class MarketDataProvider(Protocol):
    def search(self, query: str) -> list[AssetMatch]:
        """Assets matching ``query``; raises ``MarketDataUnavailable``."""
        ...

    def quotes(self, symbols: Sequence[str]) -> dict[str, Quote]:
        """Latest quotes, keyed by symbol; symbols without data are left out.

        Raises ``MarketDataUnavailable`` when the source can't be reached.
        """
        ...

    def close(self, symbol: str, on: date) -> Decimal | None:
        """The closing price of ``symbol`` on ``on`` (or the last day before), as quoted
        (it may be in a minor unit such as ``GBp``).

        ``None`` when there is no price. Raises ``MarketDataUnavailable`` when the source
        can't be reached.
        """
        ...

    def history(self, symbol: str, start: date) -> list[tuple[date, Decimal]]:
        """The daily closes of ``symbol`` from ``start`` to today, oldest first, as quoted
        (split-adjusted, not dividend-adjusted).

        Empty when there are none. Raises ``MarketDataUnavailable`` when the source can't be
        reached.
        """
        ...

    def fx_rate(self, currency: str, on: date) -> Decimal | None:
        """Units of ``currency`` per 1 EUR at the close of ``on`` (or the last day before).

        ``None`` when there is no rate. Raises ``MarketDataUnavailable`` when the source
        can't be reached.
        """
        ...
