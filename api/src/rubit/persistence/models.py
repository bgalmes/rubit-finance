"""Database models. Only inputs are stored (mortgage conditions, market orders) plus the last known
market prices; derived data is computed on request."""

from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import Dialect, String, UniqueConstraint
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel

from rubit.domain import (
    AmortizationType,
    AssetType,
    EarlyAmortization,
    MortgageConditions,
    Order,
    OrderSide,
    PaymentFrequency,
    PurchaseInfo,
    Quote,
)


class DecimalString(TypeDecorator[Decimal]):
    """Stores ``Decimal`` as TEXT so SQLite never turns money into floats."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value: Decimal | None, dialect: Dialect) -> str | None:
        return None if value is None else str(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> Decimal | None:
        return None if value is None else Decimal(value)


class MortgageMode(StrEnum):
    PURCHASE = "purchase"
    LOAN = "loan"


class MortgageRecord(SQLModel, table=True):
    __tablename__ = "mortgages"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    id: int | None = Field(default=None, primary_key=True)
    name: str
    mode: MortgageMode
    tin: Decimal = Field(sa_type=DecimalString)
    years: int
    frequency: PaymentFrequency
    purchase_price: Decimal | None = Field(default=None, sa_type=DecimalString)
    initial_savings: Decimal | None = Field(default=None, sa_type=DecimalString)
    initial_expenses: Decimal | None = Field(default=None, sa_type=DecimalString)
    loan_amount: Decimal | None = Field(default=None, sa_type=DecimalString)
    start_date: date | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def to_conditions(self) -> MortgageConditions:
        purchase = None
        if self.mode is MortgageMode.PURCHASE:
            assert self.purchase_price is not None
            purchase = PurchaseInfo(
                price=self.purchase_price,
                savings=self.initial_savings or Decimal(0),
                expenses=self.initial_expenses or Decimal(0),
            )
        return MortgageConditions(
            tin=self.tin,
            years=self.years,
            frequency=self.frequency,
            purchase=purchase,
            loan=self.loan_amount if self.mode is MortgageMode.LOAN else None,
            start_date=self.start_date,
        )


class AmortizationRecord(SQLModel, table=True):
    """An early amortization, as entered: either ``amount`` or ``periods`` is set."""

    __tablename__ = "mortgage_amortizations"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]
    __table_args__ = (UniqueConstraint("mortgage_id", "period"),)

    id: int | None = Field(default=None, primary_key=True)
    mortgage_id: int = Field(foreign_key="mortgages.id", index=True)
    period: int
    type: AmortizationType
    amount: Decimal | None = Field(default=None, sa_type=DecimalString)
    periods: int | None = None

    def to_domain(self) -> EarlyAmortization:
        return EarlyAmortization(
            period=self.period, type=self.type, amount=self.amount, periods=self.periods
        )


def as_utc(value: datetime) -> datetime:
    """SQLite drops the time zone: stored datetimes are UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class AssetRecord(SQLModel, table=True):
    """An asset that has market orders, with the details learnt when it was first added."""

    __tablename__ = "assets"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    id: int | None = Field(default=None, primary_key=True)
    symbol: str = Field(unique=True)
    name: str
    exchange: str
    type: AssetType
    currency: str
    """As quoted by Yahoo, which may be a minor unit such as ``GBp``."""
    isin: str | None = None
    """Set by broker imports, to recognise the product next time."""
    unlisted: bool = False
    """No market data: ``symbol`` is the ISIN and the last order price stands in for a quote."""
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class OrderRecord(SQLModel, table=True):
    """A buy or sell market order. ``price`` is in the asset's major currency and
    ``fx_rate`` is the units of that currency per 1 EUR on ``date``."""

    __tablename__ = "market_orders"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    id: int | None = Field(default=None, primary_key=True)
    asset_id: int = Field(foreign_key="assets.id", index=True)
    side: OrderSide
    date: date
    shares: Decimal = Field(sa_type=DecimalString)
    price: Decimal = Field(sa_type=DecimalString)
    fx_rate: Decimal = Field(sa_type=DecimalString)
    fee_eur: Decimal = Field(default=Decimal(0), sa_type=DecimalString)
    tax_eur: Decimal = Field(default=Decimal(0), sa_type=DecimalString)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def to_domain(self, symbol: str) -> Order:
        assert self.id is not None
        return Order(
            id=self.id,
            symbol=symbol,
            side=self.side,
            date=self.date,
            shares=self.shares,
            price=self.price,
            fx_rate=self.fx_rate,
            fee_eur=self.fee_eur,
            tax_eur=self.tax_eur,
        )


class OrderExternalIdRecord(SQLModel, table=True):
    """A broker's booking id of an imported order; an order split in several rows has several."""

    __tablename__ = "order_external_ids"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    external_id: str = Field(primary_key=True)
    order_id: int = Field(foreign_key="market_orders.id", index=True)


class PriceRecord(SQLModel, table=True):
    """The last price fetched for a symbol (an asset or an ``EURxxx=X`` exchange rate)."""

    __tablename__ = "market_prices"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    symbol: str = Field(primary_key=True)
    currency: str
    price: Decimal = Field(sa_type=DecimalString)
    previous_close: Decimal | None = Field(default=None, sa_type=DecimalString)
    fetched_at: datetime

    def to_quote(self) -> Quote:
        return Quote(
            symbol=self.symbol,
            currency=self.currency,
            price=self.price,
            previous_close=self.previous_close,
        )
