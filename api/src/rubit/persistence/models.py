"""Database models. Only inputs are stored (mortgage conditions, holdings) plus the last known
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
    Holding,
    MortgageConditions,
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


class HoldingRecord(SQLModel, table=True):
    """The shares held of an asset, with the asset details learnt when it was added."""

    __tablename__ = "holdings"  # pyright: ignore[reportAssignmentType, reportIncompatibleVariableOverride]

    id: int | None = Field(default=None, primary_key=True)
    symbol: str = Field(unique=True)
    name: str
    exchange: str
    type: AssetType
    currency: str
    """As quoted by Yahoo, which may be a minor unit such as ``GBp``."""
    shares: Decimal = Field(sa_type=DecimalString)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    def to_domain(self) -> Holding:
        assert self.id is not None
        return Holding(id=self.id, symbol=self.symbol, shares=self.shares)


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
