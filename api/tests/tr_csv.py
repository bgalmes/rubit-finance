"""Builds made-up Trade Republic exports for the tests."""

import csv
import io

from rubit.domain.tr_export import COLUMNS

# The trade columns, plus some the parser must ignore.
HEADER: list[str] = [
    *COLUMNS,
    "account_type",
    "amount",
    "description",
    "counterparty_name",
    "counterparty_iban",
    "payment_reference",
    "mcc_code",
]


def row(
    *,
    symbol: str = "DE0000000001",
    name: str = "Acme",
    asset_class: str = "STOCK",
    category: str = "TRADING",
    type: str = "BUY",
    shares: str = "1",
    price: str = "10",
    fee: str = "",
    tax: str = "",
    currency: str = "EUR",
    at: str = "2026-01-05T09:00:00.000Z",
    date: str | None = None,
    id: str = "t1",
) -> dict[str, str]:
    return {
        "datetime": at,
        "date": at[:10] if date is None else date,
        "category": category,
        "type": type,
        "asset_class": asset_class,
        "name": name,
        "symbol": symbol,
        "shares": shares,
        "price": price,
        "fee": fee,
        "tax": tax,
        "currency": currency,
        "transaction_id": id,
    }


def export(*rows: dict[str, str]) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, HEADER, restval="", quoting=csv.QUOTE_ALL)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()
