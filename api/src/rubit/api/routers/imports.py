"""Importing orders from a broker's export: preview the matches, then import.

The file is sent in both requests and never stored. An import is one transaction.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Request

from rubit.api.routers.investments import (
    Assets,
    MarketData,
    Orders,
    SessionDep,
    field_error,
    oversold_message,
)
from rubit.api.schemas import (
    ImportAction,
    ImportCandidateOut,
    ImportChoiceIn,
    ImportFailureOut,
    ImportIn,
    ImportPreviewIn,
    ImportPreviewOut,
    ImportProductOut,
    ImportResultOut,
    ImportWarningOut,
)
from rubit.domain import (
    EUR,
    AssetType,
    Order,
    OversoldError,
    Quote,
    TradeExport,
    TradeExportError,
    TradeOrder,
    TradeProduct,
    major_currency,
    normalize_quote,
    parse_trade_export,
    replay,
)
from rubit.domain.portfolio import round_cents
from rubit.market import MarketDataProvider
from rubit.market.openfigi import ListingFinder
from rubit.market.resolver import Product, Resolution, resolve
from rubit.persistence import AssetRecord, AssetRepository, OrderRecord, OrderRepository

router = APIRouter(prefix="/api/investments/import", tags=["import"])

PRICE_STEP = Decimal("0.00000001")
ASSET_TYPES = {
    "STOCK": AssetType.EQUITY,
    "FUND": AssetType.ETF,
    "CRYPTO": AssetType.CRYPTOCURRENCY,
}


def get_listing_finder(request: Request) -> ListingFinder:
    return request.app.state.listing_finder


Finder = Annotated[ListingFinder, Depends(get_listing_finder)]


class _Skip(Exception):
    """A product that can't be imported; the message says why."""


def _parse(content: str) -> TradeExport:
    try:
        return parse_trade_export(content)
    except TradeExportError as error:
        raise field_error("content", str(error)) from error


def _asset_type(product: TradeProduct) -> AssetType:
    return ASSET_TYPES.get(product.asset_class, AssetType.EQUITY)


def _eight_decimals(value: Decimal) -> Decimal:
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent >= -8:
        return value
    return value.quantize(PRICE_STEP, rounding=ROUND_HALF_UP)


@dataclass
class _Library:
    """What Rubit already holds, to match a file against."""

    by_symbol: dict[str, AssetRecord]
    by_isin: dict[str, AssetRecord]
    orders: dict[int, list[OrderRecord]] = field(default_factory=dict[int, list[OrderRecord]])
    """By asset id."""
    imported_ids: set[int] = field(default_factory=set[int])
    """Orders that came from a file, as opposed to entered by hand."""
    known: set[str] = field(default_factory=set[str])
    """The file's booking ids that were already imported."""

    @classmethod
    def load(cls, export: TradeExport, assets: AssetRepository, orders: OrderRepository):
        records = assets.all()
        library = cls(
            by_symbol={asset.symbol: asset for asset in records},
            by_isin={asset.isin: asset for asset in records if asset.isin},
            imported_ids=orders.imported_ids(),
            known=orders.known_external_ids(
                [i for p in export.products for order in p.orders for i in order.external_ids]
            ),
        )
        for order in orders.all():
            library.orders.setdefault(order.asset_id, []).append(order)
        return library

    def of(self, asset: AssetRecord | None) -> list[OrderRecord]:
        return [] if asset is None or asset.id is None else self.orders.get(asset.id, [])

    def new_orders(self, product: TradeProduct) -> list[TradeOrder]:
        return [o for o in product.orders if not self.known.intersection(o.external_ids)]

    def manual_orders(self, asset: AssetRecord | None) -> list[OrderRecord]:
        return [order for order in self.of(asset) if order.id not in self.imported_ids]


def _check_oversold(existing: Sequence[OrderRecord], new: Sequence[TradeOrder]) -> str | None:
    """Why ``new`` can't be added to ``existing``, if a sell takes more than is held."""
    symbol = "asset"
    orders = [record.to_domain(symbol) for record in existing]
    next_id = max((order.id for order in orders), default=0) + 1
    orders += [
        Order(next_id + i, symbol, o.side, o.date, o.shares, price=Decimal(0), fx_rate=Decimal(1))
        for i, o in enumerate(new)
    ]
    try:
        replay(orders)
    except OversoldError as error:
        return oversold_message(error)
    return None


# Preview


def _to_search(product: TradeProduct) -> Product:
    priced = [order for order in product.orders if order.price]
    last = priced[-1] if priced else None
    return Product(
        key=product.key,
        name=product.name,
        crypto=product.asset_class == "CRYPTO",
        traded_on=None if last is None else last.date,
        price_eur=None if last is None else last.price,
    )


def _product_out(
    product: TradeProduct, library: _Library, resolution: Resolution | None
) -> ImportProductOut:
    linked = library.by_isin.get(product.key)
    new = library.new_orders(product)
    proposed = None if resolution is None else resolution.proposed
    symbol = linked.symbol if linked else (proposed.symbol if proposed else None)
    target = linked or library.by_symbol.get(symbol or "")
    diff = None if resolution is None else resolution.price_diff
    return ImportProductOut(
        key=product.key,
        name=product.name,
        type=_asset_type(product),
        new_orders=len(new),
        imported_orders=len(product.orders) - len(new),
        estimated_orders=sum(order.price is None for order in new),
        asset_symbol=None if linked is None else linked.symbol,
        symbol=symbol,
        candidates=[]
        if resolution is None
        else [
            ImportCandidateOut(
                symbol=c.symbol,
                name=c.name,
                exchange=c.exchange,
                type=c.type,
                currency=major_currency(c.currency),
                price=c.price,
            )
            for c in resolution.candidates
        ],
        price_diff_pct=None if diff is None else round_cents(diff * 100),
        price_mismatch=resolution is not None and resolution.price_mismatch,
        oversold=_check_oversold(library.of(target), new),
    )


@router.post("/preview")
def preview(
    payload: Annotated[ImportPreviewIn, Body()],
    assets: Assets,
    orders: Orders,
    market_data: MarketData,
    finder: Finder,
) -> ImportPreviewOut:
    export = _parse(payload.content)
    library = _Library.load(export, assets, orders)
    resolutions = resolve(
        [_to_search(p) for p in export.products if p.key not in library.by_isin],
        market_data,
        finder,
        # A listing already held, and not linked to another product.
        prefer={symbol for symbol, asset in library.by_symbol.items() if asset.isin is None},
    )
    manual = {
        symbol: count
        for symbol, asset in library.by_symbol.items()
        if (count := len(library.manual_orders(asset)))
    }
    return ImportPreviewOut(
        products=[_product_out(p, library, resolutions.get(p.key)) for p in export.products],
        warnings=[
            ImportWarningOut(kind=w.kind, products=list(w.products)) for w in export.warnings
        ],
        cash_rows=export.cash_rows,
        manual_orders=manual,
    )


# Import


def _build_asset(
    product: TradeProduct, symbol: str | None, market_data: MarketDataProvider
) -> AssetRecord:
    """A new asset for ``product``; without ``symbol``, one without market data."""
    if symbol is None:
        return AssetRecord(
            symbol=product.key,
            name=product.name,
            exchange="",
            type=_asset_type(product),
            currency=EUR,
            unlisted=True,
        )
    quote = market_data.quotes([symbol]).get(symbol)
    if quote is None:
        raise _Skip(f"No market data found for {symbol}")
    match = next((m for m in market_data.search(symbol) if m.symbol == symbol), None)
    return AssetRecord(
        symbol=symbol,
        name=product.name if match is None else match.name,
        exchange="" if match is None else match.exchange,
        type=_asset_type(product) if match is None else match.type,
        currency=quote.currency,
    )


def _records(
    product: TradeProduct,
    new: Sequence[TradeOrder],
    asset: AssetRecord,
    market_data: MarketDataProvider,
) -> list[tuple[OrderRecord, tuple[str, ...]]]:
    """The orders to store, priced in the asset's currency, with their booking ids."""
    currency = major_currency(asset.currency)

    def rate_on(day: date) -> Decimal:
        rate = Decimal(1) if currency == EUR else market_data.fx_rate(currency, day)
        if not rate:
            raise _Skip(f"No EUR/{currency} rate found for {day.isoformat()}")
        return rate

    records: list[tuple[OrderRecord, tuple[str, ...]]] = []
    last_eur = Decimal(0)
    for order in product.orders:
        if order.price:
            last_eur = order.price
        if order not in new:
            continue
        rate = rate_on(order.date)
        if order.price is not None:
            price = order.price * rate
        else:  # units sent out: the file doesn't say at what price
            close = None if asset.unlisted else market_data.close(asset.symbol, order.date)
            if close is None:
                price = last_eur * rate
            else:
                price = normalize_quote(Quote(asset.symbol, asset.currency, close)).price
        record = OrderRecord(
            asset_id=0,
            side=order.side,
            date=order.date,
            shares=order.shares,
            price=_eight_decimals(price),
            fx_rate=rate,
            fee_eur=order.fee_eur,
            tax_eur=order.tax_eur,
        )
        records.append((record, order.external_ids))
    return records


def _import_product(
    product: TradeProduct,
    choice: ImportChoiceIn,
    library: _Library,
    assets: AssetRepository,
    orders: OrderRepository,
    market_data: MarketDataProvider,
) -> tuple[int, int]:
    """Stage the product's new orders; returns how many were added and replaced."""
    linked = library.by_isin.get(product.key)
    asset = linked or library.by_symbol.get(choice.symbol or "")
    new = library.new_orders(product)
    replaced = library.manual_orders(asset) if choice.action is ImportAction.REPLACE else []
    if not new and not replaced:
        return 0, 0
    if asset is not None and asset.isin not in (None, product.key):
        raise _Skip(f"{asset.symbol} is already used by another product ({asset.isin})")
    if asset is None:
        if choice.symbol is None and product.key in library.by_symbol:
            raise _Skip(f"There's already another asset called {product.key}")
        asset = _build_asset(product, choice.symbol, market_data)

    records = _records(product, new, asset, market_data)
    replaced_ids = {record.id for record in replaced}
    kept = [record for record in library.of(asset) if record.id not in replaced_ids]
    if oversold := _check_oversold(kept, new):
        raise _Skip(oversold)

    # Everything that can fail has been checked: stage the changes.
    asset.isin = product.key
    assets.add(asset)
    assert asset.id is not None
    library.by_symbol[asset.symbol] = library.by_isin[product.key] = asset
    for record in replaced:
        orders.remove(record)
    for record, external_ids in records:
        record.asset_id = asset.id
        orders.add(record, external_ids)
    return len(records), len(replaced)


@router.post("")
def run_import(
    payload: Annotated[ImportIn, Body()],
    session: SessionDep,
    assets: Assets,
    orders: Orders,
    market_data: MarketData,
) -> ImportResultOut:
    export = _parse(payload.content)
    library = _Library.load(export, assets, orders)
    choices = {choice.key.upper(): choice for choice in payload.products}
    result = ImportResultOut(imported_orders=0, already_imported=0, replaced_orders=0, failures=[])
    for product in export.products:
        choice = choices.get(product.key)
        if choice is None or choice.action is ImportAction.SKIP:
            continue
        result.already_imported += len(product.orders) - len(library.new_orders(product))
        try:
            added, replaced = _import_product(product, choice, library, assets, orders, market_data)
        except _Skip as reason:
            result.failures.append(
                ImportFailureOut(key=product.key, name=product.name, reason=str(reason))
            )
            continue
        result.imported_orders += added
        result.replaced_orders += replaced
    session.commit()
    return result
