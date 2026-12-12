from collections.abc import Iterator, Mapping
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, status
from sqlmodel import Session

from rubit.api.schemas import (
    AssetMatchOut,
    HoldingIn,
    HoldingOut,
    HoldingUpdateIn,
    PortfolioOut,
)
from rubit.domain import HoldingValuation, fx_symbol, major_currency, value_portfolio
from rubit.market import MarketDataProvider, PricedQuote, PriceService
from rubit.persistence import HoldingRecord, HoldingRepository, PriceRepository

router = APIRouter(prefix="/api/investments", tags=["investments"])


def get_session(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def get_holdings(session: SessionDep) -> HoldingRepository:
    return HoldingRepository(session)


def get_prices(session: SessionDep) -> PriceRepository:
    return PriceRepository(session)


def get_price_service(request: Request) -> PriceService:
    return request.app.state.price_service


def get_market_data(request: Request) -> MarketDataProvider:
    return request.app.state.market_data


Holdings = Annotated[HoldingRepository, Depends(get_holdings)]
Prices = Annotated[PriceRepository, Depends(get_prices)]
Service = Annotated[PriceService, Depends(get_price_service)]
MarketData = Annotated[MarketDataProvider, Depends(get_market_data)]


def _get_or_404(holdings: HoldingRepository, holding_id: int) -> HoldingRecord:
    record = holdings.get(holding_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Holding {holding_id} not found")
    return record


def _symbols(records: list[HoldingRecord]) -> list[str]:
    """The holdings' symbols and the exchange rates needed to value them."""
    pairs = [pair for record in records if (pair := fx_symbol(record.currency)) is not None]
    return [record.symbol for record in records] + pairs


def _holding_out(
    record: HoldingRecord, valuation: HoldingValuation, priced: Mapping[str, PricedQuote]
) -> HoldingOut:
    used = [
        found
        for symbol in (record.symbol, fx_symbol(record.currency))
        if symbol is not None and (found := priced.get(symbol)) is not None
    ]
    quote = valuation.quote
    asset = priced.get(record.symbol)
    return HoldingOut(
        id=valuation.holding.id,
        symbol=record.symbol,
        name=record.name,
        exchange=record.exchange,
        type=record.type,
        shares=record.shares,
        currency=quote.currency if quote is not None else major_currency(record.currency),
        price=None if quote is None else quote.price,
        previous_close=None if quote is None else quote.previous_close,
        value_eur=valuation.value_eur,
        change_eur=valuation.change_eur,
        change_pct=valuation.change_pct,
        weight_pct=valuation.weight_pct,
        price_as_of=None if asset is None else asset.fetched_at,
        stale=any(item.stale for item in used),
    )


def _portfolio(records: list[HoldingRecord], priced: Mapping[str, PricedQuote]) -> PortfolioOut:
    by_id = {record.id: record for record in records}
    valuation = value_portfolio(
        [record.to_domain() for record in records],
        {symbol: item.quote for symbol, item in priced.items()},
    )
    holdings = [_holding_out(by_id[row.holding.id], row, priced) for row in valuation.holdings]
    return PortfolioOut(
        total_eur=valuation.total_eur,
        change_eur=valuation.change_eur,
        change_pct=valuation.change_pct,
        incomplete=valuation.incomplete,
        stale=any(item.stale for item in priced.values()),
        as_of=min((item.fetched_at for item in priced.values()), default=None),
        holdings=holdings,
    )


def _valued(
    record: HoldingRecord,
    holdings: HoldingRepository,
    prices: PriceRepository,
    service: PriceService,
) -> HoldingOut:
    """``record`` valued within the whole portfolio, so its weight is right."""
    records = list(holdings.all())
    portfolio = _portfolio(records, service.get_quotes(_symbols(records), prices))
    return next(item for item in portfolio.holdings if item.id == record.id)


@router.get("")
def get_portfolio(holdings: Holdings, prices: Prices, service: Service) -> PortfolioOut:
    records = list(holdings.all())
    return _portfolio(records, service.get_quotes(_symbols(records), prices))


@router.get("/search")
def search_assets(
    market_data: MarketData,
    q: Annotated[str, Query(min_length=1, max_length=100, description="Name or ticker")],
) -> list[AssetMatchOut]:
    return [
        AssetMatchOut(symbol=m.symbol, name=m.name, exchange=m.exchange, type=m.type)
        for m in market_data.search(q.strip())
    ]


@router.post("/holdings", status_code=status.HTTP_201_CREATED)
def create_holding(
    payload: Annotated[HoldingIn, Body()],
    holdings: Holdings,
    prices: Prices,
    service: Service,
    market_data: MarketData,
) -> HoldingOut:
    if holdings.get_by_symbol(payload.symbol) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{payload.symbol} is already in the portfolio; edit its shares instead",
        )
    matches = market_data.search(payload.symbol)
    match = next((m for m in matches if m.symbol == payload.symbol), None)
    quote = None if match is None else service.fetch(payload.symbol, prices)
    if match is None or quote is None:
        # Same shape as FastAPI's validation errors, so the form shows it on the field.
        detail = [{"type": "value_error", "loc": ["body", "symbol"], "msg": "No market data found"}]
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)
    record = holdings.save(
        HoldingRecord(
            symbol=match.symbol,
            name=match.name,
            exchange=match.exchange,
            type=match.type,
            currency=quote.currency,
            shares=payload.shares,
        )
    )
    return _valued(record, holdings, prices, service)


@router.put("/holdings/{holding_id}")
def update_holding(
    holding_id: int,
    payload: Annotated[HoldingUpdateIn, Body()],
    holdings: Holdings,
    prices: Prices,
    service: Service,
) -> HoldingOut:
    record = _get_or_404(holdings, holding_id)
    record.shares = payload.shares
    return _valued(holdings.save(record), holdings, prices, service)


@router.delete("/holdings/{holding_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_holding(holding_id: int, holdings: Holdings) -> None:
    holdings.delete(_get_or_404(holdings, holding_id))
