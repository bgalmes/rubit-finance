import re
from collections.abc import Iterable, Sequence
from datetime import datetime

from sqlalchemy import func
from sqlmodel import Session, col, select

from rubit.domain import Quote
from rubit.persistence.models import (
    AmortizationRecord,
    AssetRecord,
    MortgageRecord,
    OrderExternalIdRecord,
    OrderRecord,
    PriceRecord,
)

DEFAULT_NAME_PATTERN = re.compile(r"^Mortgage (\d+)$")


class MortgageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def all(self) -> Sequence[MortgageRecord]:
        return self._session.exec(select(MortgageRecord).order_by(col(MortgageRecord.id))).all()

    def get(self, mortgage_id: int) -> MortgageRecord | None:
        return self._session.get(MortgageRecord, mortgage_id)

    def get_many(self, mortgage_ids: Sequence[int]) -> list[MortgageRecord]:
        """Return the records in the requested order, skipping ids that don't exist."""
        statement = select(MortgageRecord).where(col(MortgageRecord.id).in_(mortgage_ids))
        by_id = {record.id: record for record in self._session.exec(statement)}
        return [by_id[i] for i in mortgage_ids if i in by_id]

    def save(self, record: MortgageRecord) -> MortgageRecord:
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return record

    def delete(self, record: MortgageRecord) -> None:
        assert record.id is not None
        self._delete_amortizations(record.id)
        self._session.delete(record)
        self._session.commit()

    def amortizations(self, mortgage_id: int) -> Sequence[AmortizationRecord]:
        statement = (
            select(AmortizationRecord)
            .where(AmortizationRecord.mortgage_id == mortgage_id)
            .order_by(col(AmortizationRecord.period))
        )
        return self._session.exec(statement).all()

    def get_amortization(self, mortgage_id: int, period: int) -> AmortizationRecord | None:
        statement = select(AmortizationRecord).where(
            AmortizationRecord.mortgage_id == mortgage_id, AmortizationRecord.period == period
        )
        return self._session.exec(statement).first()

    def save_amortization(self, record: AmortizationRecord) -> None:
        self._session.add(record)
        self._session.commit()

    def delete_amortization(self, record: AmortizationRecord) -> None:
        self._session.delete(record)
        self._session.commit()

    def delete_amortizations(self, mortgage_id: int) -> None:
        self._delete_amortizations(mortgage_id)
        self._session.commit()

    def _delete_amortizations(self, mortgage_id: int) -> None:
        for amortization in self.amortizations(mortgage_id):
            self._session.delete(amortization)

    def next_default_name(self) -> str:
        """``Mortgage N`` with the smallest N not already used by a default-style name."""
        used: set[int] = set()
        for name in self._session.exec(select(MortgageRecord.name)):
            match = DEFAULT_NAME_PATTERN.match(name)
            if match:
                used.add(int(match.group(1)))
        n = 1
        while n in used:
            n += 1
        return f"Mortgage {n}"


class AssetRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def all(self) -> Sequence[AssetRecord]:
        return self._session.exec(select(AssetRecord).order_by(col(AssetRecord.id))).all()

    def get(self, asset_id: int) -> AssetRecord | None:
        return self._session.get(AssetRecord, asset_id)

    def get_by_symbol(self, symbol: str) -> AssetRecord | None:
        statement = select(AssetRecord).where(AssetRecord.symbol == symbol)
        return self._session.exec(statement).first()

    def save(self, record: AssetRecord) -> AssetRecord:
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return record

    def add(self, record: AssetRecord) -> AssetRecord:
        """Stage the asset without committing; it gets its id."""
        self._session.add(record)
        self._session.flush()
        return record

    def delete_if_unused(self, record: AssetRecord) -> None:
        """Delete the asset when it has no orders left."""
        statement = select(func.count()).where(OrderRecord.asset_id == record.id)
        if self._session.exec(statement).one() == 0:
            self._session.delete(record)
            self._session.commit()


class OrderRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def all(self, asset_id: int | None = None) -> Sequence[OrderRecord]:
        """Orders, newest first; only those of ``asset_id`` when given."""
        statement = select(OrderRecord)
        if asset_id is not None:
            statement = statement.where(OrderRecord.asset_id == asset_id)
        statement = statement.order_by(col(OrderRecord.date).desc(), col(OrderRecord.id).desc())
        return self._session.exec(statement).all()

    def get(self, order_id: int) -> OrderRecord | None:
        return self._session.get(OrderRecord, order_id)

    def save(self, record: OrderRecord) -> OrderRecord:
        self._session.add(record)
        self._session.commit()
        self._session.refresh(record)
        return record

    def delete(self, record: OrderRecord) -> None:
        self.remove(record)
        self._session.commit()

    def add(self, record: OrderRecord, external_ids: Iterable[str] = ()) -> OrderRecord:
        """Stage an imported order and its booking ids without committing."""
        self._session.add(record)
        self._session.flush()
        assert record.id is not None
        for external_id in external_ids:
            self._session.add(OrderExternalIdRecord(external_id=external_id, order_id=record.id))
        return record

    def remove(self, record: OrderRecord) -> None:
        """Stage the deletion of an order and its booking ids without committing."""
        statement = select(OrderExternalIdRecord).where(OrderExternalIdRecord.order_id == record.id)
        for external in self._session.exec(statement):
            self._session.delete(external)
        self._session.delete(record)
        self._session.flush()

    def known_external_ids(self, external_ids: Sequence[str]) -> set[str]:
        """Those of ``external_ids`` that were already imported."""
        column = col(OrderExternalIdRecord.external_id)
        statement = select(column).where(column.in_(external_ids))
        return set(self._session.exec(statement))

    def imported_ids(self) -> set[int]:
        """Ids of the orders that came from a broker file."""
        return set(self._session.exec(select(OrderExternalIdRecord.order_id)))


class PriceRepository:
    """The last known market prices, kept to show something when Yahoo can't be reached."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_many(self, symbols: Sequence[str]) -> list[PriceRecord]:
        statement = select(PriceRecord).where(col(PriceRecord.symbol).in_(symbols))
        return list(self._session.exec(statement))

    def upsert_many(self, quotes: Iterable[Quote], fetched_at: datetime) -> None:
        for quote in quotes:
            record = self._session.get(PriceRecord, quote.symbol) or PriceRecord(
                symbol=quote.symbol,
                currency=quote.currency,
                price=quote.price,
                fetched_at=fetched_at,
            )
            record.currency = quote.currency
            record.price = quote.price
            record.previous_close = quote.previous_close
            record.fetched_at = fetched_at
            self._session.add(record)
        self._session.commit()
