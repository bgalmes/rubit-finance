"""Yahoo Finance market data through ``yfinance``, the only module that imports it.

``yfinance`` ships without type information, so the checks that need it are relaxed in
this file only.
"""
# pyright: reportMissingTypeStubs=false, reportUnknownMemberType=false
# pyright: reportUnknownVariableType=false, reportUnknownArgumentType=false

import logging
import math
from collections.abc import Iterable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import yfinance as yf
from yfinance.exceptions import YFPricesMissingError, YFTzMissingError

from rubit.domain import EUR, AssetType, Quote, major_currency
from rubit.market.provider import AssetMatch, MarketDataUnavailable

MAX_RESULTS = 10
# Yahoo returns futures, options, indices, … too; ask for more so enough are left.
SEARCH_REQUEST_SIZE = 25
MAX_WORKERS = 8
# Closes are looked for this far back, to cover weekends and holidays.
LOOKBACK = timedelta(days=7)
# Yahoo sends many prices as float32 widened to double: ~7 significant digits are real.
SIGNIFICANT_DIGITS = 7

# Failures are reported through MarketDataUnavailable; yfinance's own logging is noise.
logging.getLogger("yfinance").setLevel(logging.CRITICAL)


def parse_search_results(
    raw: Iterable[Mapping[str, Any]], limit: int = MAX_RESULTS
) -> list[AssetMatch]:
    """Keep the results that can be held, as ``AssetMatch``es."""
    allowed = {asset_type.value for asset_type in AssetType}
    matches: list[AssetMatch] = []
    for item in raw:
        symbol = item.get("symbol")
        quote_type = item.get("quoteType")
        if not isinstance(symbol, str) or quote_type not in allowed:
            continue
        name = item.get("longname") or item.get("shortname") or symbol
        exchange = item.get("exchDisp") or item.get("exchange") or ""
        matches.append(
            AssetMatch(
                symbol=symbol,
                name=str(name),
                exchange=str(exchange),
                type=AssetType(quote_type),
            )
        )
        if len(matches) == limit:
            break
    return matches


def to_decimal(value: object) -> Decimal | None:
    """A float from Yahoo as a ``Decimal``; ``None`` when missing or not a finite number.

    Yahoo's floats carry binary noise (``338.6499938964844`` is float32 ``338.65``), so
    they are kept to ``SIGNIFICANT_DIGITS``; tiny crypto prices keep their digits too.
    """
    if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
        return None
    return Decimal(f"{value:.{SIGNIFICANT_DIGITS}g}")


class YahooMarketData:
    def search(self, query: str) -> list[AssetMatch]:
        try:
            result = yf.Search(
                query,
                max_results=SEARCH_REQUEST_SIZE,
                news_count=0,
                lists_count=0,
                raise_errors=True,
            )
            raw: list[Mapping[str, Any]] = list(result.quotes)
        except Exception as exc:
            raise MarketDataUnavailable(f"Yahoo Finance search failed: {exc}") from exc
        return parse_search_results(raw)

    def quotes(self, symbols: Sequence[str]) -> dict[str, Quote]:
        unique = list(dict.fromkeys(symbols))
        if not unique:
            return {}
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(unique))) as pool:
            results = list(pool.map(_fetch_quote, unique))
        return {quote.symbol: quote for quote in results if quote is not None}

    def close(self, symbol: str, on: date) -> Decimal | None:
        return _last_close(symbol, on)

    def history(self, symbol: str, start: date) -> list[tuple[date, Decimal]]:
        return _closes(symbol, start, raise_errors=True)

    def fx_rate(self, currency: str, on: date) -> Decimal | None:
        major = major_currency(currency)
        if major == EUR:
            return Decimal(1)
        return _last_close(f"{EUR}{major}=X", on)


def _closes(
    symbol: str, start: date, end: date | None = None, *, raise_errors: bool = False
) -> list[tuple[date, Decimal]]:
    """The daily closes of ``symbol`` from ``start`` to ``end`` (today), oldest first, not
    adjusted for dividends.

    Without ``raise_errors`` yfinance answers most failures, being offline too, with no
    prices.
    """
    try:
        history = yf.Ticker(symbol).history(
            start=start,
            end=None if end is None else end + timedelta(days=1),
            auto_adjust=False,
            raise_errors=raise_errors,
        )
        return [
            (day.date(), close)
            for day, raw in zip(history.index, history["Close"], strict=True)
            if (close := to_decimal(raw)) is not None and (end is None or day.date() <= end)
        ]
    except (KeyError, TypeError, ValueError, YFPricesMissingError, YFTzMissingError):
        return []  # no price for that symbol or those days
    except Exception as exc:
        raise MarketDataUnavailable(f"Yahoo Finance history of {symbol} failed: {exc}") from exc


def _last_close(symbol: str, on: date) -> Decimal | None:
    """The last close of ``symbol`` up to ``on``."""
    closes = _closes(symbol, on - LOOKBACK, on)
    return closes[-1][1] if closes else None


def _fetch_quote(symbol: str) -> Quote | None:
    """The quote of ``symbol``; ``None`` when Yahoo has no data for it."""
    try:
        info = yf.Ticker(symbol).fast_info
        currency = info.currency
        price = to_decimal(info.last_price)
        previous_close = to_decimal(info.previous_close)
    except (KeyError, TypeError, ValueError):
        return None  # unknown or delisted symbol: yfinance has no field to read
    except Exception as exc:
        raise MarketDataUnavailable(f"Yahoo Finance quote for {symbol} failed: {exc}") from exc
    if not isinstance(currency, str) or not currency or price is None:
        return None
    return Quote(symbol=symbol, currency=currency, price=price, previous_close=previous_close)
