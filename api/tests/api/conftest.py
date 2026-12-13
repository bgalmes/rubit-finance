from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakes import FakeListingFinder, FakeMarketData
from fastapi.testclient import TestClient

from rubit.api.app import Settings, create_app


@pytest.fixture
def market_data() -> FakeMarketData:
    return FakeMarketData()


@pytest.fixture
def listing_finder() -> FakeListingFinder:
    return FakeListingFinder()


@pytest.fixture
def client(
    tmp_path: Path, market_data: FakeMarketData, listing_finder: FakeListingFinder
) -> Iterator[TestClient]:
    settings = Settings(
        db_path=tmp_path / "data" / "rubit.db",
        web_dir=None,
        market_data=market_data,
        listing_finder=listing_finder,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def reference_loan() -> dict[str, Any]:
    """PLAN.md reference example, entered as a loan amount."""
    return {"mode": "loan", "loan_amount": "200000", "tin": "3", "years": 30}


@pytest.fixture
def reference_purchase() -> dict[str, Any]:
    """Same 200,000 € loan, derived from a purchase: 250,000 + 20,000 − 70,000."""
    return {
        "mode": "purchase",
        "name": "Flat in town",
        "purchase_price": "250000",
        "initial_savings": "70000",
        "initial_expenses": "20000",
        "tin": "3",
        "years": 30,
        "frequency": "monthly",
    }
