import datetime as dt
from collections.abc import Iterator, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlmodel import Session

from rubit.api.schemas import (
    AssetMatchOut,
    AssetSymbolIn,
    FxRateOut,
    HoldingOut,
    OrderIn,
    OrderOut,
    OrderUpdateIn,
    PortfolioOut,
    QuoteOut,
)
from rubit.domain import (
    EUR,
    Holding,
    HoldingValuation,
    Order,
    OrderSide,
    OversoldError,
    Position,
    Quote,
    fx_symbol,
    major_currency,
    normalize_quote,
    order_value_eur,
    replay,
    value_portfolio,
)
from rubit.domain.portfolio import round_cents
from rubit.market import MarketDataProvider, PricedQuote, PriceService
from rubit.persistence import (
    AssetRecord,
    AssetRepository,
    OrderRecord,
    OrderRepository,
    PriceRepository,
)

router = APIRouter(prefix="/api/investments", tags=["investments"])

AVG_PRICE_STEP = Decimal("0.000001")
PRICE_STEP = Decimal("0.00000001")


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_assets(session: SessionDep) -> AssetRepository:
    return AssetRepository(session)


def get_orders(session: SessionDep) -> OrderRepository:
    return OrderRepository(session)


def get_prices(session: SessionDep) -> PriceRepository:
    return PriceRepository(session)


def get_price_service(request: Request) -> PriceService:
    return request.app.state.price_service


def get_market_data(request: Request) -> MarketDataProvider:
    return request.app.state.market_data


Assets = Annotated[AssetRepository, Depends(get_assets)]
Orders = Annotated[OrderRepository, Depends(get_orders)]
Prices = Annotated[PriceRepository, Depends(get_prices)]
Service = Annotated[PriceService, Depends(get_price_service)]
MarketData = Annotated[MarketDataProvider, Depends(get_market_data)]


def field_error(field: str, message: str) -> HTTPException:
    """Same shape as FastAPI's validation errors, so the form shows it on the field."""
    detail = [{"type": "value_error", "loc": ["body", field], "msg": message}]
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def oversold_message(error: OversoldError) -> str:
    order = error.order
    return (
        f"The sell on {order.date.isoformat()} needs {order.shares.normalize():f} shares, "
        f"but only {error.available.normalize():f} are held then"
    )


def _last_price_quote(asset: AssetRecord, orders: Sequence[OrderRecord]) -> Quote | None:
    """For an asset without market data: the price of its latest priced order.

    ``orders`` are newest first, as the repository returns them.
    """
    for order in orders:
        if order.price > 0:
            return Quote(symbol=asset.symbol, currency=asset.currency, price=order.price)
    return None


# Portfolio


def _symbols(assets: Sequence[AssetRecord]) -> list[str]:
    """The assets' symbols and the exchange rates needed to value them."""
    pairs = [pair for asset in assets if (pair := fx_symbol(asset.currency)) is not None]
    return [asset.symbol for asset in assets] + pairs


def _holding_out(
    asset: AssetRecord,
    position: Position,
    valuation: HoldingValuation,
    priced: Mapping[str, PricedQuote],
) -> HoldingOut:
    used = [
        found
        for symbol in (asset.symbol, fx_symbol(asset.currency))
        if symbol is not None and (found := priced.get(symbol)) is not None
    ]
    quote = valuation.quote
    priced_asset = priced.get(asset.symbol)
    return HoldingOut(
        symbol=asset.symbol,
        name=asset.name,
        exchange=asset.exchange,
        type=asset.type,
        shares=position.shares,
        currency=quote.currency if quote is not None else major_currency(asset.currency),
        price=None if quote is None else quote.price,
        previous_close=None if quote is None else quote.previous_close,
        value_eur=valuation.value_eur,
        change_eur=valuation.change_eur,
        change_pct=valuation.change_pct,
        weight_pct=valuation.weight_pct,
        avg_price=position.avg_price.quantize(AVG_PRICE_STEP, rounding=ROUND_HALF_UP),
        invested_eur=valuation.cost_eur,
        pnl_eur=valuation.pnl_eur,
        pnl_pct=valuation.pnl_pct,
        price_as_of=None if priced_asset is None else priced_asset.fetched_at,
        stale=any(item.stale for item in used),
        unlisted=asset.unlisted,
    )


def _domain_orders(records: Sequence[OrderRecord], symbols: Mapping[int, str]) -> list[Order]:
    return [record.to_domain(symbols[record.asset_id]) for record in records]


@router.get("")
def get_portfolio(assets: Assets, orders: Orders, prices: Prices, service: Service) -> PortfolioOut:
    by_id = {asset.id: asset for asset in assets.all() if asset.id is not None}
    records = orders.all()
    positions = replay(_domain_orders(records, {i: a.symbol for i, a in by_id.items()}))
    held = [asset for asset in by_id.values() if asset.symbol in positions]
    listed = [asset for asset in held if not asset.unlisted]
    priced = service.get_quotes(_symbols(listed), prices) if listed else {}
    quotes = {symbol: item.quote for symbol, item in priced.items()}
    for asset in held:
        if asset.unlisted:
            own = [record for record in records if record.asset_id == asset.id]
            if quote := _last_price_quote(asset, own):
                quotes[asset.symbol] = quote
    valuation = value_portfolio(
        [
            Holding(symbol=p.symbol, shares=p.shares, cost_eur=p.cost_eur)
            for p in positions.values()
        ],
        quotes,
    )
    by_symbol = {asset.symbol: asset for asset in held}
    return PortfolioOut(
        total_eur=valuation.total_eur,
        change_eur=valuation.change_eur,
        change_pct=valuation.change_pct,
        invested_eur=valuation.invested_eur,
        pnl_eur=valuation.pnl_eur,
        pnl_pct=valuation.pnl_pct,
        incomplete=valuation.incomplete,
        stale=any(item.stale for item in priced.values()),
        as_of=min((item.fetched_at for item in priced.values()), default=None),
        holdings=[
            _holding_out(by_symbol[row.holding.symbol], positions[row.holding.symbol], row, priced)
            for row in valuation.holdings
        ],
    )


# Market data


@router.get("/search")
def search_assets(
    market_data: MarketData,
    q: Annotated[str, Query(min_length=1, max_length=100, description="Name or ticker")],
) -> list[AssetMatchOut]:
    return [
        AssetMatchOut(symbol=m.symbol, name=m.name, exchange=m.exchange, type=m.type)
        for m in market_data.search(q.strip())
    ]


@router.get("/quote")
def get_quote(
    assets: Assets,
    orders: Orders,
    prices: Prices,
    service: Service,
    symbol: Annotated[str, Query(min_length=1, max_length=32)],
) -> QuoteOut:
    """An asset's currency and latest price, to fill in an order."""
    wanted = symbol.strip().upper()
    asset = assets.get_by_symbol(wanted)
    if asset is not None and asset.unlisted:
        assert asset.id is not None
        if last := _last_price_quote(asset, orders.all(asset.id)):
            return QuoteOut(symbol=wanted, currency=last.currency, price=last.price, stale=True)
    priced = service.get_quotes([wanted], prices).get(wanted)
    if priced is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No market data found for {wanted}")
    quote = normalize_quote(priced.quote)
    return QuoteOut(symbol=wanted, currency=quote.currency, price=quote.price, stale=priced.stale)


@router.get("/fx")
def get_fx_rate(
    market_data: MarketData,
    currency: Annotated[str, Query(min_length=3, max_length=3, description="e.g. USD or GBp")],
    date: Annotated[dt.date, Query(description="The day of the rate")],
) -> FxRateOut:
    """The EUR exchange rate of ``currency`` on ``date``, to pre-fill an order's rate."""
    major = major_currency(currency)
    rate = market_data.fx_rate(major, date)
    if rate is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, f"No EUR/{major} rate found for {date.isoformat()}"
        )
    return FxRateOut(currency=major, date=date, rate=rate)


# Orders


def _order_out(record: OrderRecord, asset: AssetRecord) -> OrderOut:
    assert record.id is not None
    return OrderOut(
        id=record.id,
        symbol=asset.symbol,
        name=asset.name,
        type=asset.type,
        side=record.side,
        date=record.date,
        shares=record.shares,
        price=record.price,
        currency=major_currency(asset.currency),
        fx_rate=record.fx_rate,
        value_eur=round_cents(order_value_eur(record.shares, record.price, record.fx_rate)),
        fee_eur=record.fee_eur,
        tax_eur=record.tax_eur,
    )


def _check_replay(orders: Sequence[Order]) -> None:
    """Reject the change when it leaves any sell taking more shares than are held."""
    try:
        replay(orders)
    except OversoldError as error:
        raise field_error("shares", oversold_message(error)) from error


def _asset_orders(orders: OrderRepository, asset: AssetRecord) -> list[Order]:
    assert asset.id is not None
    return _domain_orders(orders.all(asset.id), {asset.id: asset.symbol})


def _new_asset(
    symbol: str, market_data: MarketDataProvider, service: PriceService, prices: PriceRepository
) -> AssetRecord:
    """An asset to buy, checked to have market data."""
    match = next((m for m in market_data.search(symbol) if m.symbol == symbol), None)
    quote = None if match is None else service.fetch(symbol, prices)
    if match is None or quote is None:
        raise field_error("symbol", "No market data found")
    return AssetRecord(
        symbol=match.symbol,
        name=match.name,
        exchange=match.exchange,
        type=match.type,
        currency=quote.currency,
    )


def _get_order_or_404(orders: OrderRepository, order_id: int) -> OrderRecord:
    record = orders.get(order_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Order {order_id} not found")
    return record


def _asset_of(assets: AssetRepository, record: OrderRecord) -> AssetRecord:
    asset = assets.get(record.asset_id)
    assert asset is not None
    return asset


@router.get("/orders")
def list_orders(
    assets: Assets,
    orders: Orders,
    symbol: Annotated[str | None, Query(max_length=32, description="Only this asset")] = None,
) -> list[OrderOut]:
    """Orders, newest first."""
    by_id = {asset.id: asset for asset in assets.all()}
    asset_id = None
    if symbol is not None:
        asset = assets.get_by_symbol(symbol.strip().upper())
        if asset is None:
            return []
        asset_id = asset.id
    return [_order_out(record, by_id[record.asset_id]) for record in orders.all(asset_id)]


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    payload: Annotated[OrderIn, Body()],
    assets: Assets,
    orders: Orders,
    prices: Prices,
    service: Service,
    market_data: MarketData,
) -> OrderOut:
    asset = assets.get_by_symbol(payload.symbol)
    if asset is None and payload.side is OrderSide.SELL:
        raise field_error("symbol", f"No {payload.symbol} shares are held")
    if asset is not None:
        existing = _asset_orders(orders, asset)
        new_id = max((order.id for order in existing), default=0) + 1
        new = Order(
            id=new_id,
            symbol=asset.symbol,
            side=payload.side,
            date=payload.date,
            shares=payload.shares,
            price=payload.price,
            fx_rate=payload.fx_rate,
            fee_eur=payload.fee_eur,
            tax_eur=payload.tax_eur,
        )
        _check_replay([*existing, new])
    else:
        asset = assets.save(_new_asset(payload.symbol, market_data, service, prices))
    assert asset.id is not None
    record = orders.save(
        OrderRecord(
            asset_id=asset.id,
            side=payload.side,
            date=payload.date,
            shares=payload.shares,
            price=payload.price,
            fx_rate=payload.fx_rate,
            fee_eur=payload.fee_eur,
            tax_eur=payload.tax_eur,
        )
    )
    return _order_out(record, asset)


@router.put("/orders/{order_id}")
def update_order(
    order_id: int,
    payload: Annotated[OrderUpdateIn, Body()],
    assets: Assets,
    orders: Orders,
) -> OrderOut:
    record = _get_order_or_404(orders, order_id)
    asset = _asset_of(assets, record)
    others = [order for order in _asset_orders(orders, asset) if order.id != order_id]
    updated = Order(
        id=order_id,
        symbol=asset.symbol,
        side=record.side,
        date=payload.date,
        shares=payload.shares,
        price=payload.price,
        fx_rate=payload.fx_rate,
        fee_eur=payload.fee_eur,
        tax_eur=payload.tax_eur,
    )
    _check_replay([*others, updated])
    record.date = payload.date
    record.shares = payload.shares
    record.price = payload.price
    record.fx_rate = payload.fx_rate
    record.fee_eur = payload.fee_eur
    record.tax_eur = payload.tax_eur
    return _order_out(orders.save(record), asset)


@router.delete("/orders/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_order(order_id: int, assets: Assets, orders: Orders) -> None:
    record = _get_order_or_404(orders, order_id)
    asset = _asset_of(assets, record)
    others = [order for order in _asset_orders(orders, asset) if order.id != order_id]
    try:
        replay(others)
    except OversoldError as error:
        reason = oversold_message(error)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Can't delete this order: {reason[0].lower()}{reason[1:]}",
        ) from error
    orders.delete(record)
    assets.delete_if_unused(asset)


# Assets


@router.put("/assets/{symbol}/symbol")
def set_asset_symbol(
    symbol: str,
    payload: Annotated[AssetSymbolIn, Body()],
    session: SessionDep,
    assets: Assets,
    orders: Orders,
    market_data: MarketData,
) -> AssetMatchOut:
    """Give an asset without market data its listing.

    Its orders were priced in EUR; for a listing in another currency they're converted at
    each order's date, so what they cost in EUR doesn't change.
    """
    asset = assets.get_by_symbol(symbol.upper())
    if asset is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Asset {symbol} not found")
    if not asset.unlisted:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{asset.symbol} already has market data")
    wanted = payload.symbol
    if wanted != asset.symbol and assets.get_by_symbol(wanted) is not None:
        raise field_error("symbol", f"{wanted} is already another asset")
    quote = market_data.quotes([wanted]).get(wanted)
    if quote is None:
        raise field_error("symbol", "No market data found")
    match = next((m for m in market_data.search(wanted) if m.symbol == wanted), None)

    currency = major_currency(quote.currency)
    assert asset.id is not None
    for record in orders.all(asset.id):
        rate = Decimal(1) if currency == EUR else market_data.fx_rate(currency, record.date)
        if not rate:
            raise field_error(
                "symbol", f"No EUR/{currency} rate found for {record.date.isoformat()}"
            )
        price = record.price / record.fx_rate * rate
        record.price = price.quantize(PRICE_STEP, rounding=ROUND_HALF_UP)
        record.fx_rate = rate
        session.add(record)

    asset.symbol = wanted
    asset.currency = quote.currency
    asset.unlisted = False
    if match is not None:
        asset.name, asset.exchange, asset.type = match.name, match.exchange, match.type
    assets.save(asset)
    return AssetMatchOut(
        symbol=asset.symbol, name=asset.name, exchange=asset.exchange, type=asset.type
    )
