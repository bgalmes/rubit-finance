"""Daily price histories with an in-memory cache."""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from rubit.market.provider import MarketDataProvider

DEFAULT_TTL = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class _Cached:
    start: date
    fetched_at: datetime
    closes: list[tuple[date, Decimal]]


def _utc_now() -> datetime:
    return datetime.now(UTC)


class HistoryService:
    """Fetches daily closes, reusing those fetched less than ``ttl`` ago.

    Histories aren't stored: when the source can't be reached there is none to show. One
    instance is shared by all requests.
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
        self._cache: dict[str, _Cached] = {}
        self._lock = threading.Lock()

    def get(self, symbol: str, start: date) -> list[tuple[date, Decimal]]:
        """The closes of ``symbol`` from ``start``, oldest first.

        Raises ``MarketDataUnavailable`` when they aren't cached and the source can't be
        reached.
        """
        now = self._clock()
        with self._lock:
            cached = self._cache.get(symbol)
        if cached is None or cached.start > start or now - cached.fetched_at >= self._ttl:
            cached = _Cached(start, now, self._provider.history(symbol, start))
            if cached.closes:  # an empty answer may be a passing failure: ask again
                with self._lock:
                    self._cache[symbol] = cached
        return [(day, close) for day, close in cached.closes if day >= start]
