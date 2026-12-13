from decimal import Decimal

import pytest
from tr_csv import export, row

from rubit.domain import OrderSide, TradeExportError, TradeWarningKind, parse_trade_export

D = Decimal


def test_buys_and_sells() -> None:
    result = parse_trade_export(
        export(
            row(shares="-1", price="12", type="SELL", at="2026-02-01T10:00:00.000Z", id="b"),
            row(shares="3", price="10", fee="-1.00", tax="-0.10", id="a"),
        )
    )
    [product] = result.products
    assert (product.key, product.name, product.asset_class) == ("DE0000000001", "Acme", "STOCK")
    buy, sell = product.orders
    assert (buy.side, buy.shares, buy.price) == (OrderSide.BUY, D(3), D(10))
    assert (buy.fee_eur, buy.tax_eur, buy.external_ids) == (D(1), D("0.10"), ("a",))
    assert (sell.side, sell.shares, sell.price) == (OrderSide.SELL, D(1), D(12))


def test_a_repeated_booking_counts_once() -> None:
    result = parse_trade_export(export(row(id="a"), row(id="a")))
    assert result.products[0].orders[0].shares == D(1)


def test_split_rows_are_one_order() -> None:
    result = parse_trade_export(
        export(
            row(shares="100", fee="-1.00", at="2026-01-05T09:00:00.293Z", id="a"),
            row(shares="2.5", at="2026-01-05T09:00:00.298Z", id="b"),
            # Same price, but a later order.
            row(shares="1", at="2026-01-05T09:00:15.000Z", id="c"),
        )
    )
    first, second = result.products[0].orders
    assert (first.shares, first.fee_eur, first.external_ids) == (D("102.5"), D(1), ("a", "b"))
    assert second.external_ids == ("c",)


def test_deliveries_change_the_holding() -> None:
    crypto = {"asset_class": "CRYPTO", "symbol": "XRP", "name": "XRP", "category": "DELIVERY"}
    result = parse_trade_export(
        export(
            row(type="FREE_RECEIPT", price="", shares="5", id="a", **crypto),
            row(
                type="FREE_DELIVERY",
                price="",
                shares="-2",
                at="2026-03-01T00:00:00Z",
                id="b",
                **crypto,
            ),
        )
    )
    receipt, delivery = result.products[0].orders
    assert (receipt.side, receipt.price) == (OrderSide.BUY, D(0))
    assert (delivery.side, delivery.shares, delivery.price) == (OrderSide.SELL, D(2), None)


def test_what_is_left_out() -> None:
    result = parse_trade_export(
        export(
            row(category="CASH", type="DIVIDEND", id="a"),
            row(category="CASH", type="CARD_TRANSACTION", asset_class="", symbol="", id="b"),
            row(asset_class="BOND", name="Bond 2030", id="c"),
            row(asset_class="BOND", name="Bond 2030", category="DELIVERY", type="MIGRATION"),
            row(category="DELIVERY", type="MIGRATION", id="d"),
            row(category="CORPORATE_ACTION", type="SPLIT", name="Split Co", id="e"),
            row(type="BUY_CANCELLED", name="Cancelled Co", id="f"),
            row(category="DELIVERY", type="NEW_THING", name="Odd Co", id="g"),
            row(currency="USD", name="Dollar Co", id="h"),
        )
    )
    assert result.products == ()
    assert result.cash_rows == 2
    assert {w.kind: w.products for w in result.warnings} == {
        TradeWarningKind.BONDS: ("Bond 2030",),
        TradeWarningKind.CORPORATE_ACTION: ("Split Co",),
        TradeWarningKind.CANCELLED_BUY: ("Cancelled Co",),
        TradeWarningKind.UNKNOWN_ROW: ("Odd Co", "Dollar Co"),
    }


def test_a_byte_order_mark_is_ignored() -> None:
    assert len(parse_trade_export("﻿" + export(row())).products) == 1


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("", "missing the columns datetime"),
        ("a,b\n1,2\n", "isn't a Trade Republic"),
        (export(row(shares="many")), "Line 2"),
        (export(row(shares="NaN")), "Line 2"),
        (export(row(shares="0")), "Line 2"),
        (export(row(price="-1")), "Line 2"),
        (export(row(date="today")), "Line 2"),
        (export(row(symbol="")), "no ISIN"),
        # A field over the csv module's size limit.
        (export(row(name="x" * 200_000)), "isn't a valid CSV file"),
    ],
)
def test_unreadable_files(content: str, message: str) -> None:
    with pytest.raises(TradeExportError, match=message):
        parse_trade_export(content)
