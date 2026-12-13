from datetime import date
from decimal import Decimal

import pytest

from rubit.domain import Order, OrderSide, OversoldError, position_steps, replay

D = Decimal
BUY = OrderSide.BUY
SELL = OrderSide.SELL


def order(
    id: int,
    side: OrderSide,
    day: str,
    shares: str,
    price: str = "10",
    fx: str = "1",
    symbol: str = "A",
    fee: str = "0",
    tax: str = "0",
) -> Order:
    return Order(
        id=id,
        symbol=symbol,
        side=side,
        date=date.fromisoformat(day),
        shares=D(shares),
        price=D(price),
        fx_rate=D(fx),
        fee_eur=D(fee),
        tax_eur=D(tax),
    )


class TestReplay:
    def test_buy_fees_and_taxes_are_part_of_the_eur_cost_only(self) -> None:
        position = replay([order(1, BUY, "2026-01-10", "10", "10", fx="2", fee="1", tax="0.5")])[
            "A"
        ]
        assert position.cost_eur == D("51.5")
        assert position.avg_price == D(10)

    def test_sell_fees_leave_the_remaining_cost_alone(self) -> None:
        position = replay(
            [
                order(1, BUY, "2026-01-10", "10", fee="1"),
                order(2, SELL, "2026-02-10", "5", fee="1", tax="2"),
            ]
        )["A"]
        assert position.cost_eur == D("50.5")

    def test_no_orders(self) -> None:
        assert replay([]) == {}

    def test_buys_add_up_at_the_weighted_average(self) -> None:
        position = replay(
            [order(1, BUY, "2026-01-10", "10", "10"), order(2, BUY, "2026-02-10", "30", "20")]
        )["A"]
        assert position.shares == D(40)
        assert position.cost_native == D(700)
        assert position.cost_eur == D(700)
        assert position.avg_price == D("17.5")

    def test_cost_in_eur_uses_each_orders_rate(self) -> None:
        position = replay(
            [
                order(1, BUY, "2026-01-10", "10", "100", fx="1.25"),  # 800 €
                order(2, BUY, "2026-02-10", "10", "100", fx="1.00"),  # 1000 €
            ]
        )["A"]
        assert position.cost_eur == D(1800)
        assert position.avg_price == D(100)

    def test_partial_sell_keeps_the_average(self) -> None:
        position = replay(
            [
                order(1, BUY, "2026-01-10", "10", "10"),
                order(2, BUY, "2026-01-11", "10", "20"),
                order(3, SELL, "2026-03-01", "5", "50"),
            ]
        )["A"]
        assert position.shares == D(15)
        assert position.avg_price == D(15)
        assert position.cost_eur == D(225)

    def test_selling_everything_closes_the_position(self) -> None:
        orders = [order(1, BUY, "2026-01-10", "2.5"), order(2, SELL, "2026-01-20", "2.5")]
        assert replay(orders) == {}

    def test_orders_are_applied_by_date_not_by_id(self) -> None:
        orders = [order(1, SELL, "2026-05-01", "5"), order(2, BUY, "2026-01-01", "5")]
        assert replay(orders) == {}

    def test_same_day_buy_goes_before_sell(self) -> None:
        orders = [order(1, SELL, "2026-05-01", "5"), order(2, BUY, "2026-05-01", "8")]
        assert replay(orders)["A"].shares == D(3)

    def test_oversell(self) -> None:
        orders = [order(1, BUY, "2026-01-10", "3.5"), order(2, SELL, "2026-02-01", "4")]
        with pytest.raises(OversoldError) as raised:
            replay(orders)
        assert raised.value.order.id == 2
        assert raised.value.available == D("3.5")
        assert str(raised.value) == "Only 3.5 shares of A held on 2026-02-01"

    def test_sell_before_the_buy_is_oversold(self) -> None:
        orders = [order(1, BUY, "2026-03-01", "5"), order(2, SELL, "2026-02-01", "1")]
        with pytest.raises(OversoldError) as raised:
            replay(orders)
        assert raised.value.available == D(0)

    def test_assets_are_independent(self) -> None:
        positions = replay(
            [
                order(1, BUY, "2026-01-10", "1", symbol="A"),
                order(2, BUY, "2026-01-10", "2", symbol="B"),
                order(3, SELL, "2026-01-11", "1", symbol="A"),
            ]
        )
        assert list(positions) == ["B"]


class TestPositionSteps:
    def test_one_step_per_day_as_replay_would_leave_it(self) -> None:
        orders = [
            order(3, SELL, "2026-02-01", "15"),
            order(1, BUY, "2026-01-10", "10", "10"),
            order(2, BUY, "2026-01-10", "5", "12", fee="1"),
            order(4, BUY, "2026-03-01", "2", "20"),
            order(5, SELL, "2026-04-01", "1", "30"),
        ]
        steps = position_steps(orders)
        assert [day for day, _ in steps] == [
            date(2026, 1, 10),
            date(2026, 2, 1),
            date(2026, 3, 1),
            date(2026, 4, 1),
        ]
        assert steps[1][1] is None  # sold out
        for day, position in steps:
            assert position == replay([o for o in orders if o.date <= day]).get("A")
