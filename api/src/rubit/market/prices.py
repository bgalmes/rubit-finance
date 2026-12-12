"""Market prices with a short in-memory cache and the database as a fallback."""

import threading
from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from rubit.domain import Quote
from rubit.market.provider import MarketDataProvider, MarketDataUnavailable
from rubit.persistence import PriceRepository, as_utc

DEFAULT_TTL = timedelta(minutes=15)


@dataclass(frozen=True, slots=True)
class PricedQuote:
    quote: Quote
    fetched_at: datetime
    stale: bool
    """The source couldn't be reached and this is the last known price."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


class PriceService:
    """Fetches quotes, reusing those fetched less than ``ttl`` ago.

    Every fetched quote is also stored, so that when the source can't be reached the
    last known price can be shown instead, marked stale. One instance is shared by all
    requests; the database session is passed on each call.
    """

    def __init__(
        self,
        provider: MarketDataProvider,
        ttl: timedelta = DEFAULT_TTL,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._provider = provider
        self._ttl = ttl
        self._clock = clock
        self._cache: dict[str, PricedQuote] = {}
        self._lock = threading.Lock()

    def get_quotes(self, symbols: Sequence[str], prices: PriceRepository) -> dict[str, PricedQuote]:
        """Quotes for ``symbols``: cached, fetched, or else the last known (stale).

        Symbols with no data at all are left out.
        """
        wanted = list(dict.fromkeys(symbols))
        now = self._clock()
        with self._lock:
            result = {
                symbol: self._cache[symbol]
                for symbol in wanted
                if symbol in self._cache and now - self._cache[symbol].fetched_at < self._ttl
            }
        missing = [symbol for symbol in wanted if symbol not in result]
        if not missing:
            return result
        with suppress(MarketDataUnavailable):  # fall back to the last known prices
            result.update(self._fetch(missing, prices))
        fallback = [symbol for symbol in missing if symbol not in result]
        if fallback:
            for record in prices.get_many(fallback):
                result[record.symbol] = PricedQuote(
                    quote=record.to_quote(), fetched_at=as_utc(record.fetched_at), stale=True
                )
        return result

    def fetch(self, symbol: str, prices: PriceRepository) -> Quote | None:
        """A fresh quote of ``symbol``; ``None`` if it has no data.

        Raises ``MarketDataUnavailable`` when the source can't be reached.
        """
        priced = self._fetch([symbol], prices).get(symbol)
        return None if priced is None else priced.quote

    def _fetch(self, symbols: Sequence[str], prices: PriceRepository) -> dict[str, PricedQuote]:
        quotes = self._provider.quotes(symbols)
        fetched_at = self._clock()
        if quotes:
            prices.upsert_many(quotes.values(), fetched_at)
        fetched = {
            symbol: PricedQuote(quote=quote, fetched_at=fetched_at, stale=False)
            for symbol, quote in quotes.items()
        }
        with self._lock:
            self._cache.update(fetched)
        return fetched
