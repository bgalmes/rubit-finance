"""The market data interface the rest of the app depends on."""

from collections.abc import Sequence
from dataclasses import dataclass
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
