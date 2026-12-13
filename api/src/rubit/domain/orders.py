"""Positions computed from market orders.

Pure Python: no framework imports, so it can be tested in isolation.

Orders are replayed by date; on the same date buys go before sells, then by id. The cost
of a position is tracked at the weighted average: a buy adds what it cost, a sell takes
away its share of the cost, so the average price stays the same. Prices are in the asset's
(major) currency and ``fx_rate`` is the units of that currency per 1 EUR on the order date.
A buy's fee and tax (in EUR) are part of its EUR cost, but not of the average price; a
sell's only reduce what the sale brought in, so they don't change the position.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

ZERO = Decimal(0)


class OrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True, slots=True)
class Order:
    id: int
    symbol: str
    side: OrderSide
    date: date
    shares: Decimal
    price: Decimal
    fx_rate: Decimal
    fee_eur: Decimal = ZERO
    tax_eur: Decimal = ZERO


@dataclass(frozen=True, slots=True)
class Position:
    """The shares held of one asset and what they cost, at full precision."""

    symbol: str
    shares: Decimal
    cost_eur: Decimal
    cost_native: Decimal

    @property
    def avg_price(self) -> Decimal:
        """Average buy price per share, in the asset's currency."""
        return self.cost_native / self.shares


class OversoldError(Exception):
    """A sell takes more shares than are held at its date."""

    def __init__(self, order: Order, available: Decimal) -> None:
        self.order = order
        self.available = available
        super().__init__(
            f"Only {available.normalize():f} shares of {order.symbol} "
            f"held on {order.date.isoformat()}"
        )


def _sort_key(order: Order) -> tuple[date, int, int]:
    return (order.date, 0 if order.side is OrderSide.BUY else 1, order.id)


def replay(orders: Iterable[Order]) -> dict[str, Position]:
    """The open positions after ``orders``, keyed by symbol; sold-out assets are left out.

    Raises ``OversoldError`` for the first sell that takes more shares than are held.
    """
    positions: dict[str, Position] = {}
    for order in sorted(orders, key=_sort_key):
        current = positions.get(order.symbol) or Position(order.symbol, ZERO, ZERO, ZERO)
        if order.side is OrderSide.BUY:
            positions[order.symbol] = Position(
                symbol=order.symbol,
                shares=current.shares + order.shares,
                cost_eur=current.cost_eur
                + order_value_eur(order.shares, order.price, order.fx_rate)
                + order.fee_eur
                + order.tax_eur,
                cost_native=current.cost_native + order.shares * order.price,
            )
            continue
        if order.shares > current.shares:
            raise OversoldError(order, current.shares)
        left = current.shares - order.shares
        if left == ZERO:
            positions.pop(order.symbol, None)
            continue
        kept = left / current.shares
        positions[order.symbol] = Position(
            symbol=order.symbol,
            shares=left,
            cost_eur=current.cost_eur * kept,
            cost_native=current.cost_native * kept,
        )
    return positions


def order_value_eur(shares: Decimal, price: Decimal, fx_rate: Decimal) -> Decimal:
    return shares * price / fx_rate
