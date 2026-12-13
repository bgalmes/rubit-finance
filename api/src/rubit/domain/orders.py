"""Positions computed from market orders.

Pure Python: no framework imports, so it can be tested in isolation.

Orders are replayed by date; on the same date buys go before sells, then by id. The cost
of a position is tracked at the weighted average: a buy adds what it cost, a sell takes
away its share of the cost, so the average price stays the same. Prices are in the asset's
(major) currency and ``fx_rate`` is the units of that currency per 1 EUR on the order date.
A buy's fee and tax (in EUR) are part of its EUR cost, but not of the average price; a
sell's only reduce what the sale brought in, so they don't change the position.
"""

from collections.abc import Iterable, Iterator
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


def _apply(current: Position, order: Order) -> Position | None:
    """``current`` after ``order``; ``None`` when the order sells it out.

    Raises ``OversoldError`` when a sell takes more shares than are held.
    """
    if order.side is OrderSide.BUY:
        return Position(
            symbol=order.symbol,
            shares=current.shares + order.shares,
            cost_eur=current.cost_eur
            + order_value_eur(order.shares, order.price, order.fx_rate)
            + order.fee_eur
            + order.tax_eur,
            cost_native=current.cost_native + order.shares * order.price,
        )
    if order.shares > current.shares:
        raise OversoldError(order, current.shares)
    left = current.shares - order.shares
    if left == ZERO:
        return None
    kept = left / current.shares
    return Position(
        symbol=order.symbol,
        shares=left,
        cost_eur=current.cost_eur * kept,
        cost_native=current.cost_native * kept,
    )


def _steps(orders: Iterable[Order]) -> Iterator[tuple[Order, Position | None]]:
    """Each order, in the order they apply, with the position of its asset after it."""
    positions: dict[str, Position] = {}
    for order in sorted(orders, key=_sort_key):
        current = positions.get(order.symbol) or Position(order.symbol, ZERO, ZERO, ZERO)
        position = _apply(current, order)
        if position is None:
            positions.pop(order.symbol, None)
        else:
            positions[order.symbol] = position
        yield order, position


def replay(orders: Iterable[Order]) -> dict[str, Position]:
    """The open positions after ``orders``, keyed by symbol; sold-out assets are left out.

    Raises ``OversoldError`` for the first sell that takes more shares than are held.
    """
    positions: dict[str, Position] = {}
    for order, position in _steps(orders):
        if position is None:
            positions.pop(order.symbol, None)
        else:
            positions[order.symbol] = position
    return positions


def position_steps(orders: Iterable[Order]) -> list[tuple[date, Position | None]]:
    """The position of one asset at the end of each day it has orders, oldest first.

    ``orders`` are all of the same asset; ``None`` stands for sold out.
    """
    by_day = {order.date: position for order, position in _steps(orders)}
    return list(by_day.items())


def order_value_eur(shares: Decimal, price: Decimal, fx_rate: Decimal) -> Decimal:
    return shares * price / fx_rate
