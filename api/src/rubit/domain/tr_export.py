"""Reading Trade Republic's CSV transaction export.

Pure Python: no framework imports, so it can be tested in isolation.

Only the columns that describe trades are read; the counterparty names, IBANs and payment
references in the file are never looked at. Trade Republic's prices, fees and taxes are
in EUR, and sells have negative shares.
"""

import csv
import io
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from rubit.domain.orders import ZERO, OrderSide

COLUMNS = (
    "datetime",
    "date",
    "category",
    "type",
    "asset_class",
    "name",
    "symbol",
    "shares",
    "price",
    "fee",
    "tax",
    "currency",
    "transaction_id",
)
# TR books one order in several rows a few milliseconds apart.
SPLIT_WINDOW = timedelta(seconds=1)


class TradeExportError(ValueError):
    """The file isn't a readable Trade Republic export."""


class TradeWarningKind(StrEnum):
    BONDS = "bonds"
    CORPORATE_ACTION = "corporate_action"
    CANCELLED_BUY = "cancelled_buy"
    UNKNOWN_ROW = "unknown_row"


@dataclass(frozen=True, slots=True)
class TradeWarning:
    """Rows that were left out; ``products`` names what they were about."""

    kind: TradeWarningKind
    products: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TradeOrder:
    side: OrderSide
    date: date
    shares: Decimal
    price: Decimal | None
    """EUR per share; ``None`` for units sent out, which the file doesn't price."""
    fee_eur: Decimal
    tax_eur: Decimal
    external_ids: tuple[str, ...]
    """The ``transaction_id`` of every row merged into this order."""


@dataclass(frozen=True, slots=True)
class TradeProduct:
    key: str
    """The ISIN, or the code of a crypto (``BTC``)."""
    name: str
    asset_class: str
    """TR's: ``STOCK``, ``FUND``, ``CRYPTO``…"""
    orders: tuple[TradeOrder, ...]
    """Oldest first."""


@dataclass(frozen=True, slots=True)
class TradeExport:
    products: tuple[TradeProduct, ...]
    warnings: tuple[TradeWarning, ...]
    cash_rows: int


@dataclass(frozen=True, slots=True)
class _Row:
    at: datetime
    order: TradeOrder


def _number(row: Mapping[str, str], column: str) -> Decimal:
    value = Decimal(row[column] or "0")
    if not value.is_finite():
        raise InvalidOperation
    return value


def _order(row: Mapping[str, str], side: OrderSide, price: Decimal | None) -> _Row:
    shares = abs(_number(row, "shares"))
    if shares == ZERO or not row["transaction_id"] or (price is not None and price < ZERO):
        raise ValueError
    return _Row(
        at=datetime.fromisoformat(row["datetime"]),
        order=TradeOrder(
            side=side,
            date=date.fromisoformat(row["date"]),
            shares=shares,
            price=price,
            fee_eur=abs(_number(row, "fee")),
            tax_eur=abs(_number(row, "tax")),
            external_ids=(row["transaction_id"],),
        ),
    )


def _merge_splits(rows: Iterable[_Row]) -> tuple[TradeOrder, ...]:
    """Oldest first, joining rows of the same side and price booked together."""
    merged: list[_Row] = []
    last: dict[tuple[OrderSide, Decimal | None], int] = {}
    for row in sorted(rows, key=lambda r: r.at):
        key = (row.order.side, row.order.price)
        index = last.get(key)
        if index is None or row.at - merged[index].at > SPLIT_WINDOW:
            last[key] = len(merged)
            merged.append(row)
            continue
        first = merged[index].order
        merged[index] = replace(
            merged[index],
            order=replace(
                first,
                shares=first.shares + row.order.shares,
                fee_eur=first.fee_eur + row.order.fee_eur,
                tax_eur=first.tax_eur + row.order.tax_eur,
                external_ids=first.external_ids + row.order.external_ids,
            ),
        )
    return tuple(row.order for row in merged)


def parse_trade_export(content: str) -> TradeExport:
    """The orders in an export, grouped by product, and what was left out.

    Raises ``TradeExportError`` when the file can't be read; the message never quotes
    the file's contents.
    """
    reader = csv.DictReader(io.StringIO(content.removeprefix("﻿")), restval="")
    missing = [column for column in COLUMNS if column not in (reader.fieldnames or ())]
    if missing:
        raise TradeExportError(
            "This isn't a Trade Republic transaction export: "
            f"missing the columns {', '.join(missing)}"
        )

    rows: dict[str, list[_Row]] = {}
    names: dict[str, tuple[str, str]] = {}
    left_out: dict[TradeWarningKind, dict[str, None]] = {}
    cash_rows = 0
    seen: set[str] = set()

    def leave_out(kind: TradeWarningKind, row: Mapping[str, str]) -> None:
        label = row["name"] or row["symbol"] or f"{row['category']}/{row['type']}"
        left_out.setdefault(kind, {})[label] = None

    try:
        for line, row in enumerate(reader, start=2):
            category, kind = row["category"], row["type"]
            if category == "CASH":
                cash_rows += 1
                continue
            if row["asset_class"] == "BOND":
                leave_out(TradeWarningKind.BONDS, row)
                continue
            if category == "CORPORATE_ACTION":
                leave_out(TradeWarningKind.CORPORATE_ACTION, row)
                continue
            if category == "DELIVERY" and kind == "MIGRATION":
                continue  # an internal move: its rows add up to nothing
            if category == "TRADING" and kind == "BUY_CANCELLED":
                leave_out(TradeWarningKind.CANCELLED_BUY, row)
                continue
            try:
                if category == "TRADING" and kind in ("BUY", "SELL") and row["currency"] == "EUR":
                    side = OrderSide.BUY if kind == "BUY" else OrderSide.SELL
                    parsed = _order(row, side, _number(row, "price"))
                elif category == "DELIVERY" and kind == "FREE_RECEIPT":
                    parsed = _order(row, OrderSide.BUY, _number(row, "price"))
                elif category == "DELIVERY" and kind == "FREE_DELIVERY":
                    price = _number(row, "price") if row["price"] else None
                    parsed = _order(row, OrderSide.SELL, price)
                else:
                    leave_out(TradeWarningKind.UNKNOWN_ROW, row)
                    continue
            except (ValueError, InvalidOperation) as error:
                raise TradeExportError(f"Line {line} of the file can't be read") from error
            if row["transaction_id"] in seen:
                continue  # the same booking twice
            seen.add(row["transaction_id"])
            key = row["symbol"].strip().upper()
            if not key:
                raise TradeExportError(f"Line {line} of the file has no ISIN or crypto code")
            rows.setdefault(key, []).append(parsed)
            names.setdefault(key, (row["name"] or key, row["asset_class"]))
    except csv.Error as error:
        raise TradeExportError("The file isn't a valid CSV file") from error

    return TradeExport(
        products=tuple(
            TradeProduct(
                key=key,
                name=names[key][0],
                asset_class=names[key][1],
                orders=_merge_splits(found),
            )
            for key, found in rows.items()
        ),
        warnings=tuple(
            TradeWarning(kind=kind, products=tuple(labels)) for kind, labels in left_out.items()
        ),
        cash_rows=cash_rows,
    )
