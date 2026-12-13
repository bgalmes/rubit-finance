import os
from pathlib import Path

from platformdirs import user_data_path
from sqlalchemy import Engine, inspect, text
from sqlmodel import create_engine

from rubit.persistence.models import MortgageRecord

DB_PATH_ENV = "RUBIT_DB_PATH"


def default_db_path() -> Path:
    """``$RUBIT_DB_PATH``, or ``rubit.db`` in the OS app-data directory."""
    if env_path := os.environ.get(DB_PATH_ENV):
        return Path(env_path)
    return user_data_path("rubit-finance", appauthor=False) / "rubit.db"


def create_db_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    MortgageRecord.metadata.create_all(engine)
    _add_missing_columns(engine)
    _drop_legacy_tables(engine)
    return engine


def _drop_legacy_tables(engine: Engine) -> None:
    """Holdings (shares only) were replaced by market orders; they aren't migrated."""
    with engine.begin() as connection:
        connection.execute(text("DROP TABLE IF EXISTS holdings"))


# Columns added after their table was first released: (table, column, SQL type).
_ADDED_COLUMNS = (
    ("mortgages", "start_date", "DATE"),
    ("assets", "isin", "VARCHAR"),
    ("assets", "unlisted", "BOOLEAN NOT NULL DEFAULT 0"),
    ("market_orders", "fee_eur", "VARCHAR NOT NULL DEFAULT '0'"),
    ("market_orders", "tax_eur", "VARCHAR NOT NULL DEFAULT '0'"),
)


def _add_missing_columns(engine: Engine) -> None:
    """Bring databases created before a column existed up to date (no migration tool yet)."""
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, column, sql_type in _ADDED_COLUMNS:
            if column not in {found["name"] for found in inspector.get_columns(table)}:
                connection.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {sql_type}"))
