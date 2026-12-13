"""Portfolio valuation in EUR from market quotes.

Pure Python: no framework imports, so it can be tested in isolation.
Money is computed with ``Decimal`` at full precision and rounded to cents (half-up) only
in the results; percentages are rounded to 2 decimals.

Exchange rates use Yahoo's ``EURxxx=X`` pairs, quoted as units of ``xxx`` per 1 EUR, so a
native amount converts to EUR by dividing by the rate. The daily change compares today's
EUR value with yesterday's (previous close over the previous FX close), so it includes
the exchange-rate move.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum

ZERO = Decimal(0)
CENT = Decimal("0.01")
HUNDRED = Decimal(100)

EUR = "EUR"

MINOR_UNITS: Mapping[str, str] = {"GBp": "GBP", "GBX": "GBP", "ZAc": "ZAR", "ILA": "ILS"}
"""Currencies Yahoo quotes in hundredths of the major unit (pence, cents, agorot)."""


class AssetType(StrEnum):
    """The kinds of asset that can be held, named after Yahoo's quote types."""

    EQUITY = "EQUITY"
    ETF = "ETF"
    MUTUALFUND = "MUTUALFUND"
    CRYPTOCURRENCY = "CRYPTOCURRENCY"


def round_cents(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class Quote:
    """A market quote: the latest price and the previous session's close."""

    symbol: str
    currency: str
    price: Decimal
    previous_close: Decimal | None = None


@dataclass(frozen=True, slots=True)
class Holding:
    """The shares held of one asset and what they cost in EUR."""

    symbol: str
    shares: Decimal
    cost_eur: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class HoldingValuation:
    holding: Holding
    quote: Quote | None
    """The quote in the major currency unit; ``None`` when the asset has no price."""
    value_eur: Decimal | None
    previous_value_eur: Decimal | None
    change_eur: Decimal | None
    change_pct: Decimal | None
    weight_pct: Decimal | None
    cost_eur: Decimal
    pnl_eur: Decimal | None
    """Unrealized gain: value − cost."""
    pnl_pct: Decimal | None


@dataclass(frozen=True, slots=True)
class PortfolioValuation:
    total_eur: Decimal
    change_eur: Decimal | None
    change_pct: Decimal | None
    invested_eur: Decimal
    """What the holdings cost, all of them."""
    pnl_eur: Decimal | None
    """Unrealized gain of the holdings that have a value."""
    pnl_pct: Decimal | None
    incomplete: bool
    """Some holding couldn't be valued and is left out of the totals and weights."""
    holdings: list[HoldingValuation]
    """Sorted by EUR value, largest first; holdings without a value last."""


def major_currency(currency: str) -> str:
    """``GBp`` → ``GBP``; major currencies are returned unchanged."""
    return MINOR_UNITS.get(currency, currency)


def normalize_quote(quote: Quote) -> Quote:
    """Express a quote in the major currency unit (``GBp 1234`` → ``GBP 12.34``)."""
    if quote.currency not in MINOR_UNITS:
        return quote
    previous = None if quote.previous_close is None else quote.previous_close / HUNDRED
    return replace(
        quote,
        currency=major_currency(quote.currency),
        price=quote.price / HUNDRED,
        previous_close=previous,
    )


def fx_symbol(currency: str) -> str | None:
    """Yahoo symbol of the EUR exchange rate for ``currency``; ``None`` for EUR itself."""
    major = major_currency(currency)
    return None if major == EUR else f"{EUR}{major}=X"


def _percent(part: Decimal, whole: Decimal) -> Decimal | None:
    return None if whole == ZERO else round_cents(part / whole * HUNDRED)


@dataclass(frozen=True, slots=True)
class _Raw:
    """Full-precision EUR values of one holding."""

    quote: Quote | None
    value: Decimal | None
    previous: Decimal | None


def _raw_value(holding: Holding, quotes: Mapping[str, Quote]) -> _Raw:
    found = quotes.get(holding.symbol)
    if found is None:
        return _Raw(None, None, None)
    quote = normalize_quote(found)
    pair = fx_symbol(quote.currency)
    if pair is None:
        rate, previous_rate = Decimal(1), Decimal(1)
    else:
        fx = quotes.get(pair)
        if fx is None or fx.price <= ZERO:
            return _Raw(quote, None, None)
        rate, previous_rate = fx.price, fx.previous_close
    value = holding.shares * quote.price / rate
    previous = None
    if quote.previous_close is not None and previous_rate is not None and previous_rate > ZERO:
        previous = holding.shares * quote.previous_close / previous_rate
    return _Raw(quote, value, previous)


def _sort_key(valuation: HoldingValuation) -> tuple[bool, Decimal, str]:
    value = valuation.value_eur
    return (value is None, -(value or ZERO), valuation.holding.symbol)


def value_portfolio(holdings: Iterable[Holding], quotes: Mapping[str, Quote]) -> PortfolioValuation:
    """Value ``holdings`` in EUR. ``quotes`` holds the assets' and the FX pairs' quotes."""
    holdings = list(holdings)
    raws = [(holding, _raw_value(holding, quotes)) for holding in holdings]
    total = sum((raw.value for _, raw in raws if raw.value is not None), ZERO)
    # The portfolio change only counts holdings with both today's and yesterday's value.
    with_change = [
        (raw.value, raw.previous)
        for _, raw in raws
        if raw.value is not None and raw.previous is not None
    ]
    previous_total = sum((previous for _, previous in with_change), ZERO)
    change_total = sum((value for value, _ in with_change), ZERO) - previous_total

    valued = [(holding.cost_eur, raw.value) for holding, raw in raws if raw.value is not None]
    valued_cost = sum((cost for cost, _ in valued), ZERO)
    pnl_total = sum((value for _, value in valued), ZERO) - valued_cost

    valuations: list[HoldingValuation] = []
    for holding, raw in raws:
        change = None
        if raw.value is not None and raw.previous is not None:
            change = raw.value - raw.previous
        pnl = None if raw.value is None else raw.value - holding.cost_eur
        valuations.append(
            HoldingValuation(
                holding=holding,
                quote=raw.quote,
                value_eur=None if raw.value is None else round_cents(raw.value),
                previous_value_eur=None if raw.previous is None else round_cents(raw.previous),
                change_eur=None if change is None else round_cents(change),
                change_pct=None
                if change is None or raw.previous is None
                else _percent(change, raw.previous),
                weight_pct=None if raw.value is None else _percent(raw.value, total),
                cost_eur=round_cents(holding.cost_eur),
                pnl_eur=None if pnl is None else round_cents(pnl),
                pnl_pct=None if pnl is None else _percent(pnl, holding.cost_eur),
            )
        )
    valuations.sort(key=_sort_key)

    return PortfolioValuation(
        total_eur=round_cents(total),
        change_eur=round_cents(change_total) if with_change else None,
        change_pct=_percent(change_total, previous_total) if with_change else None,
        invested_eur=round_cents(sum((holding.cost_eur for holding in holdings), ZERO)),
        pnl_eur=round_cents(pnl_total) if valued else None,
        pnl_pct=_percent(pnl_total, valued_cost) if valued else None,
        incomplete=any(raw.value is None for _, raw in raws),
        holdings=valuations,
    )
