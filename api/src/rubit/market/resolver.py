"""Finding the Yahoo Finance listing of a broker's product.

Yahoo has most products in EUR, but its ISIN search often returns only the home listing
(in USD or pence). So, in order: a crypto maps to ``<code>-EUR``; else an ISIN search;
else a search by name; else OpenFIGI's German listings; else the home listing.

A match is checked by comparing its close on the day of the last trade with the price
paid, which catches a wrong company with a similar name.
"""

import re
from collections.abc import Callable, Sequence, Set
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from rubit.domain import EUR, AssetType, Quote, normalize_quote
from rubit.market.openfigi import ListingFinder
from rubit.market.provider import AssetMatch, MarketDataProvider, MarketDataUnavailable

MAX_WORKERS = 4
# A difference above this between the market's close and the price paid is flagged.
PRICE_TOLERANCE = Decimal("0.10")
# How many candidates are price-checked before giving up on finding a matching one.
MAX_PRICE_CHECKS = 4
# German venues first (where TR's prices come from), then other big euro exchanges.
SUFFIX_PREFERENCE = ("DE", "F", "SG", "PA", "AS", "MI", "MC")


@dataclass(frozen=True, slots=True)
class Product:
    """What is known of a product to look for."""

    key: str
    """ISIN, or crypto code."""
    name: str
    crypto: bool
    traded_on: date | None = None
    price_eur: Decimal | None = None
    """The price paid on ``traded_on``, to check a match against."""


@dataclass(frozen=True, slots=True)
class Candidate:
    symbol: str
    name: str
    exchange: str
    type: AssetType
    currency: str
    """As Yahoo quotes it, which may be a minor unit such as ``GBp``."""
    price: Decimal
    """Latest price, in the major unit of ``currency``."""


@dataclass(frozen=True, slots=True)
class Resolution:
    candidates: tuple[Candidate, ...] = ()
    """Best first."""
    proposed: Candidate | None = None
    price_diff: Decimal | None = None
    """(close − paid) / paid for ``proposed``; ``None`` when it couldn't be compared."""

    @property
    def price_mismatch(self) -> bool:
        return self.price_diff is not None and abs(self.price_diff) > PRICE_TOLERANCE


def search_name(name: str) -> str:
    """The name without trailing notes such as ``(ADR)`` or ``(Acc)``."""
    return re.sub(r"(\s*\([^)]*\))+\s*$", "", name).strip() or name


def _suffix_rank(symbol: str) -> int:
    _, _, suffix = symbol.rpartition(".")
    return SUFFIX_PREFERENCE.index(suffix) if suffix in SUFFIX_PREFERENCE else 99


class _Resolver:
    def __init__(self, provider: MarketDataProvider) -> None:
        self._provider = provider

    def _quotes(self, symbols: Sequence[str]) -> dict[str, Quote]:
        try:
            return self._provider.quotes(symbols)
        except MarketDataUnavailable:
            # One odd symbol mustn't hide the others.
            found: dict[str, Quote] = {}
            for symbol in symbols:
                with suppress(MarketDataUnavailable):
                    found.update(self._provider.quotes([symbol]))
            return found

    def candidates(self, matches: Sequence[AssetMatch]) -> list[Candidate]:
        quotes = self._quotes([match.symbol for match in matches])
        found: list[Candidate] = []
        for match in matches:
            if (quote := quotes.get(match.symbol)) is not None:
                found.append(
                    Candidate(
                        symbol=match.symbol,
                        name=match.name,
                        exchange=match.exchange,
                        type=match.type,
                        currency=quote.currency,
                        price=normalize_quote(quote).price,
                    )
                )
        return found

    def _securities(self, query: str) -> list[Candidate]:
        matches = self._provider.search(query)
        return self.candidates([m for m in matches if m.type is not AssetType.CRYPTOCURRENCY])

    def search(self, product: Product) -> tuple[list[Candidate], list[Candidate]]:
        """``(EUR listings, other listings)``, each best first, before asking OpenFIGI."""
        if product.crypto:
            symbol = f"{product.key}-{EUR}"
            match = AssetMatch(symbol, product.name, "", AssetType.CRYPTOCURRENCY)
            return self.candidates([match]), []

        by_isin = self._securities(product.key)
        eur = sorted(
            (c for c in by_isin if c.currency == EUR),
            # Yahoo's ``<ISIN>.SG`` listings are thinly described: use them last.
            key=lambda c: (c.symbol.startswith(product.key), _suffix_rank(c.symbol)),
        )
        others = [c for c in by_isin if c.currency != EUR]
        if eur:
            return eur, others
        by_name = self._securities(search_name(product.name))
        eur = sorted(
            (c for c in by_name if c.currency == EUR), key=lambda c: _suffix_rank(c.symbol)
        )
        return eur, others

    def price_diff(self, product: Product, candidate: Candidate) -> Decimal | None:
        if product.traded_on is None or not product.price_eur:
            return None
        try:
            close = self._provider.close(candidate.symbol, product.traded_on)
            if close is None:
                return None
            quote = normalize_quote(Quote(candidate.symbol, candidate.currency, close))
            rate = self._provider.fx_rate(quote.currency, product.traded_on)
        except MarketDataUnavailable:
            return None
        if not rate:
            return None
        return (quote.price / rate - product.price_eur) / product.price_eur

    def choose(self, product: Product, eur: list[Candidate], others: list[Candidate]) -> Resolution:
        """Propose the best listing whose price matches, else the best one, flagged."""
        ranked = eur + others
        if not ranked:
            return Resolution()
        # Only EUR listings compete; without one, the home listing is the proposal.
        pool = (eur or others[:1])[:MAX_PRICE_CHECKS]
        first: Resolution | None = None
        for candidate in pool:
            resolution = Resolution(tuple(ranked), candidate, self.price_diff(product, candidate))
            if not resolution.price_mismatch:
                return resolution
            first = first or resolution
        assert first is not None
        return first


def _map[T, R](function: Callable[[T], R], items: Sequence[T]) -> list[R]:
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(items))) as pool:
        return list(pool.map(function, items))


def resolve(
    products: Sequence[Product],
    provider: MarketDataProvider,
    finder: ListingFinder,
    prefer: Set[str] = frozenset(),
) -> dict[str, Resolution]:
    """A resolution per product key. A candidate in ``prefer`` (a listing already held) is
    proposed over the others. Raises ``MarketDataUnavailable`` if Yahoo is down."""
    resolver = _Resolver(provider)
    searched = dict(zip((p.key for p in products), _map(resolver.search, products), strict=True))

    unresolved = [p for p in products if not p.crypto and not searched[p.key][0]]
    listings = finder.listings([p.key for p in unresolved]) if unresolved else {}

    def finish(product: Product) -> Resolution:
        eur, others = searched[product.key]
        if symbols := listings.get(product.key):
            matches = [AssetMatch(s, product.name, "", AssetType.EQUITY) for s in symbols]
            eur = [c for c in resolver.candidates(matches) if c.currency == EUR]
        resolution = resolver.choose(product, eur, others)
        held = next((c for c in resolution.candidates if c.symbol in prefer), None)
        if held is None or held == resolution.proposed:
            return resolution
        return Resolution(resolution.candidates, held, resolver.price_diff(product, held))

    return dict(zip((p.key for p in products), _map(finish, products), strict=True))
