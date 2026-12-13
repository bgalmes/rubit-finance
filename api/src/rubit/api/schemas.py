"""HTTP request/response schemas. Decimals are serialized as JSON strings."""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from rubit.domain import AmortizationType, AssetType, OrderSide, PaymentFrequency
from rubit.domain.mortgage import MAX_TIN, MAX_YEARS, MIN_YEARS
from rubit.persistence import MortgageMode

Money = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


class MortgageBaseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=100)
    tin: Annotated[Decimal, Field(ge=0, le=MAX_TIN, max_digits=7, decimal_places=4)]
    years: int = Field(ge=MIN_YEARS, le=MAX_YEARS)
    frequency: PaymentFrequency = PaymentFrequency.MONTHLY
    start_date: dt.date | None = None
    """The signing date; the rest of its month pays interest only."""

    @field_validator("name")
    @classmethod
    def blank_name_is_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


class PurchaseMortgageIn(MortgageBaseIn):
    mode: Literal[MortgageMode.PURCHASE]
    purchase_price: Annotated[Money, Field(gt=0)]
    initial_savings: Annotated[Money, Field(ge=0)] = Decimal(0)
    initial_expenses: Annotated[Money, Field(ge=0)] = Decimal(0)


class LoanMortgageIn(MortgageBaseIn):
    mode: Literal[MortgageMode.LOAN]
    loan_amount: Annotated[Money, Field(gt=0)]


MortgageIn = Annotated[PurchaseMortgageIn | LoanMortgageIn, Field(discriminator="mode")]


class AmortizationIn(BaseModel):
    """An early amortization: an ``amount``, or (``periods`` type) the ``periods`` to cut."""

    model_config = ConfigDict(extra="forbid")

    type: AmortizationType
    amount: Annotated[Money, Field(gt=0)] | None = None
    periods: int | None = Field(default=None, ge=1)


class AmortizationOut(BaseModel):
    period: int
    type: AmortizationType
    amount: Decimal | None
    periods: int | None
    applied_amount: Decimal
    """The amount actually repaid (derived when given as a number of periods)."""
    applied_periods: int | None
    """Periods cut from the term (``periods`` type only; ``None`` for capital)."""


class AmortizationRowOut(BaseModel):
    period: int
    year: int
    payment: Decimal
    interest: Decimal
    principal: Decimal
    early_amortization: Decimal
    balance: Decimal
    amortized: Decimal
    date: dt.date | None
    """First day of the payment month, when the mortgage has a signing date."""


class MortgageOut(BaseModel):
    id: int
    name: str
    mode: MortgageMode
    tin: Decimal
    years: int
    frequency: PaymentFrequency
    start_date: dt.date | None
    end_date: dt.date | None
    """Month of the last payment, when the mortgage has a signing date."""
    purchase_price: Decimal | None
    initial_savings: Decimal | None
    initial_expenses: Decimal | None
    down_payment: Decimal | None
    loan_amount: Decimal
    purchase_percentage: Decimal | None
    payment: Decimal
    current_payment: Decimal
    total_interest: Decimal
    total_paid: Decimal
    total_early_amortized: Decimal
    number_of_payments: int
    interest_saved: Decimal
    payments_saved: int


class MortgageDetailOut(MortgageOut):
    amortizations: list[AmortizationOut]
    schedule: list[AmortizationRowOut]


class ComparisonOut(BaseModel):
    mortgages: list[MortgageOut]


# Investments


Shares = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=6)]
Price = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=8)]
FxRate = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=8)]


class OrderUpdateIn(BaseModel):
    """An order's editable fields."""

    model_config = ConfigDict(extra="forbid")

    date: dt.date
    price: Price
    """Per share, in the asset's currency (the major unit: ``GBP`` for ``GBp`` quotes)."""
    fx_rate: FxRate
    """Units of the asset's currency per 1 EUR on ``date``; 1 for EUR assets."""
    shares: Shares

    @field_validator("date")
    @classmethod
    def not_in_the_future(cls, value: dt.date) -> dt.date:
        if value > dt.date.today():
            raise ValueError("The date can't be in the future")
        return value


class OrderIn(OrderUpdateIn):
    symbol: str = Field(min_length=1, max_length=32)
    """A Yahoo Finance symbol, as returned by the search."""
    side: OrderSide

    @field_validator("symbol")
    @classmethod
    def strip_symbol(cls, value: str) -> str:
        return value.strip().upper()


class OrderOut(BaseModel):
    id: int
    symbol: str
    name: str
    type: AssetType
    side: OrderSide
    date: dt.date
    shares: Decimal
    price: Decimal
    currency: str
    """The currency ``price`` is in (the major unit)."""
    fx_rate: Decimal
    value_eur: Decimal
    """shares · price / fx_rate, rounded to cents."""


class QuoteOut(BaseModel):
    symbol: str
    currency: str
    """The major unit: ``GBP`` for assets quoted in ``GBp``."""
    price: Decimal
    stale: bool


class FxRateOut(BaseModel):
    currency: str
    date: dt.date
    rate: Decimal
    """Units of ``currency`` per 1 EUR."""


class AssetMatchOut(BaseModel):
    symbol: str
    name: str
    exchange: str
    type: AssetType


class HoldingOut(BaseModel):
    symbol: str
    name: str
    exchange: str
    type: AssetType
    shares: Decimal
    currency: str
    """The currency ``price`` is in (the major unit: ``GBP`` for assets quoted in ``GBp``)."""
    price: Decimal | None
    previous_close: Decimal | None
    value_eur: Decimal | None
    change_eur: Decimal | None
    change_pct: Decimal | None
    weight_pct: Decimal | None
    avg_price: Decimal
    """Average buy price per share, in ``currency``."""
    invested_eur: Decimal
    """What the shares held cost, at the weighted average."""
    pnl_eur: Decimal | None
    """Unrealized gain: value − invested."""
    pnl_pct: Decimal | None
    price_as_of: dt.datetime | None
    """When the price was fetched."""
    stale: bool
    """The price is the last known one: Yahoo Finance couldn't be reached."""


class PortfolioOut(BaseModel):
    total_eur: Decimal
    change_eur: Decimal | None
    change_pct: Decimal | None
    invested_eur: Decimal
    pnl_eur: Decimal | None
    """Unrealized gain of the holdings that have a price."""
    pnl_pct: Decimal | None
    incomplete: bool
    """Some holding has no price and is left out of the total and the weights."""
    stale: bool
    """Some price is the last known one: Yahoo Finance couldn't be reached."""
    as_of: dt.datetime | None
    """When the oldest price shown was fetched."""
    holdings: list[HoldingOut]
