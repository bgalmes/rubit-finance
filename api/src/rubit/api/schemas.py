"""HTTP request/response schemas. Decimals are serialized as JSON strings."""

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from rubit.domain import (
    AmortizationType,
    AssetType,
    HistoryRange,
    OrderSide,
    PaymentFrequency,
    TradeWarningKind,
)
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


Shares = Annotated[Decimal, Field(gt=0, max_digits=20, decimal_places=10)]
# 0 is a price too: units received for free.
Price = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=8)]
Cost = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=8)]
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
    fee_eur: Cost = Decimal(0)
    """The broker's fee, in EUR."""
    tax_eur: Cost = Decimal(0)
    """Transaction taxes, in EUR."""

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
    """shares · price / fx_rate, rounded to cents; fee and tax not included."""
    fee_eur: Decimal
    tax_eur: Decimal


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
    """What the shares held cost, at the weighted average, with the buys' fees and taxes."""
    pnl_eur: Decimal | None
    """Unrealized gain: value − invested."""
    pnl_pct: Decimal | None
    price_as_of: dt.datetime | None
    """When the price was fetched."""
    stale: bool
    """The price is the last known one: Yahoo Finance couldn't be reached."""
    unlisted: bool
    """No market data: ``symbol`` is the ISIN and the price is that of the last order."""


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


# Asset details


class ValuePointOut(BaseModel):
    date: dt.date
    value_eur: Decimal
    invested_eur: Decimal


class ValueHistoryOut(BaseModel):
    range: HistoryRange
    weekly: bool
    """One point per week, as the range is over two years; otherwise one per day."""
    points: list[ValuePointOut]
    """Empty when no price is known."""


class ProjectionReason(StrEnum):
    """Why an asset has no projection."""

    UNLISTED = "unlisted"
    NOT_HELD = "not_held"
    SHORT_HISTORY = "short_history"


class ProjectionPointOut(BaseModel):
    date: dt.date
    p10: Decimal
    p50: Decimal
    p90: Decimal
    contributed: Decimal
    """Today's value plus the contributions up to ``date``, without any growth."""


class ProjectionOut(BaseModel):
    reason: ProjectionReason | None
    """Set, with no points, when there is no projection."""
    measured_return_pct: Decimal | None
    """Median annual growth of the price in its history, in EUR."""
    annual_return_pct: Decimal | None
    """The one the scenarios use: the measured one, capped."""
    capped: bool
    volatility_pct: Decimal | None
    history_from: dt.date | None
    """The first day of the history the figures come from."""
    points: list[ProjectionPointOut]


# Broker import

MAX_EXPORT_CHARS = 5_000_000


def _symbol(value: str | None) -> str | None:
    return (value or "").strip().upper() or None


class AssetSymbolIn(BaseModel):
    """The listing to give an asset that has none."""

    symbol: str = Field(min_length=1, max_length=32)

    @field_validator("symbol")
    @classmethod
    def strip_symbol(cls, value: str) -> str:
        return value.strip().upper()


class ImportPreviewIn(BaseModel):
    content: str = Field(max_length=MAX_EXPORT_CHARS)
    """The text of Trade Republic's CSV export. It isn't stored."""


class ImportAction(StrEnum):
    IMPORT = "import"
    """Add the file's orders, keeping any entered by hand."""
    REPLACE = "replace"
    """Add the file's orders and delete those entered by hand."""
    SKIP = "skip"


class ImportChoiceIn(BaseModel):
    key: str = Field(max_length=32)
    action: ImportAction
    symbol: str | None = Field(default=None, max_length=32)
    """The Yahoo listing; ``None`` to import without market data."""

    @field_validator("symbol")
    @classmethod
    def strip_symbol(cls, value: str | None) -> str | None:
        return _symbol(value)


class ImportIn(ImportPreviewIn):
    products: list[ImportChoiceIn] = Field(max_length=2000)
    """One entry per product to import; products left out are skipped."""


class ImportCandidateOut(AssetMatchOut):
    currency: str
    price: Decimal
    """Latest price, in ``currency`` (the major unit)."""


class ImportProductOut(BaseModel):
    key: str
    """The ISIN, or the code of a crypto."""
    name: str
    type: AssetType
    new_orders: int
    imported_orders: int
    """Orders of the file that are already in Rubit."""
    estimated_orders: int
    """New orders the file doesn't price (units sent out): the market's price is used."""
    asset_symbol: str | None
    """The asset this product was imported into before."""
    symbol: str | None
    """The proposed listing; ``None`` when nothing was found."""
    candidates: list[ImportCandidateOut]
    price_diff_pct: Decimal | None
    """Market close vs. the price paid on the last trade, for the proposed listing."""
    price_mismatch: bool
    oversold: str | None
    """Why its orders can't be replayed: it sells more than was bought."""


class ImportWarningOut(BaseModel):
    kind: TradeWarningKind
    products: list[str]


class ImportPreviewOut(BaseModel):
    products: list[ImportProductOut]
    warnings: list[ImportWarningOut]
    cash_rows: int
    manual_orders: dict[str, int]
    """Orders entered by hand, counted by asset symbol."""


class ImportFailureOut(BaseModel):
    key: str
    name: str
    reason: str


class ImportResultOut(BaseModel):
    imported_orders: int
    already_imported: int
    replaced_orders: int
    failures: list[ImportFailureOut]
