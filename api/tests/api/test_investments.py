from datetime import timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from fakes import FakeMarketData
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from rubit.domain import AssetType
from rubit.market import PriceService
from rubit.persistence import HoldingRecord, HoldingRepository

Payload = dict[str, Any]


@pytest.fixture(autouse=True)
def assets(market_data: FakeMarketData) -> None:
    market_data.add("AAPL", "Apple Inc.", "USD", "250", "240")
    market_data.add("SAN.MC", "Banco Santander", "EUR", "5", "5", exchange="Madrid")
    market_data.add("VOD.L", "Vodafone Group", "GBp", "100", "100", exchange="London")
    market_data.add("VOO", "Vanguard S&P 500 ETF", "USD", "500", type=AssetType.ETF)
    market_data.set_price("EURUSD=X", "USD", "1.25", "1.20")
    market_data.set_price("EURGBP=X", "GBP", "0.8", "0.8")


def add(client: TestClient, symbol: str, shares: str) -> Payload:
    response = client.post("/api/investments/holdings", json={"symbol": symbol, "shares": shares})
    assert response.status_code == 201, response.text
    return response.json()


def app_of(client: TestClient) -> FastAPI:
    return cast(FastAPI, client.app)


def disable_cache(client: TestClient, market_data: FakeMarketData) -> None:
    app_of(client).state.price_service = PriceService(market_data, ttl=timedelta(0))


def portfolio(client: TestClient) -> Payload:
    response = client.get("/api/investments")
    assert response.status_code == 200, response.text
    return response.json()


class TestSearch:
    def test_matches(self, client: TestClient) -> None:
        response = client.get("/api/investments/search", params={"q": "vanguard"})
        assert response.status_code == 200
        assert response.json() == [
            {"symbol": "VOO", "name": "Vanguard S&P 500 ETF", "exchange": "NASDAQ", "type": "ETF"}
        ]

    def test_query_is_required(self, client: TestClient) -> None:
        assert client.get("/api/investments/search", params={"q": ""}).status_code == 422

    def test_unavailable(self, client: TestClient, market_data: FakeMarketData) -> None:
        market_data.down = True
        response = client.get("/api/investments/search", params={"q": "apple"})
        assert response.status_code == 503
        assert "Yahoo Finance" in response.json()["detail"]


class TestCreate:
    def test_usd_asset(self, client: TestClient) -> None:
        body = add(client, "aapl", "2.5")
        assert body["symbol"] == "AAPL"
        assert body["name"] == "Apple Inc."
        assert body["exchange"] == "NASDAQ"
        assert body["type"] == "EQUITY"
        assert body["currency"] == "USD"
        assert body["shares"] == "2.5"
        assert body["price"] == "250"
        assert body["previous_close"] == "240"
        assert body["value_eur"] == "500.00"  # 2.5 · 250 / 1.25
        assert body["change_eur"] == "0.00"  # 2.5 · 240 / 1.20 = 500 too
        assert body["weight_pct"] == "100.00"
        assert body["stale"] is False
        assert body["price_as_of"] is not None

    def test_weight_is_within_the_portfolio(self, client: TestClient) -> None:
        add(client, "SAN.MC", "100")  # 500 €
        assert add(client, "AAPL", "2.5")["weight_pct"] == "50.00"

    def test_minor_unit_asset_is_shown_in_major_unit(self, client: TestClient) -> None:
        body = add(client, "VOD.L", "100")
        assert body["currency"] == "GBP"
        assert body["price"] == "1"
        assert body["value_eur"] == "125.00"

    def test_duplicate(self, client: TestClient) -> None:
        add(client, "AAPL", "1")
        response = client.post("/api/investments/holdings", json={"symbol": "AAPL", "shares": "3"})
        assert response.status_code == 409
        assert "already" in response.json()["detail"]

    def test_unknown_symbol(self, client: TestClient) -> None:
        response = client.post("/api/investments/holdings", json={"symbol": "NOPE", "shares": "1"})
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "symbol"]

    def test_symbol_without_price(self, client: TestClient, market_data: FakeMarketData) -> None:
        del market_data.prices["AAPL"]
        response = client.post("/api/investments/holdings", json={"symbol": "AAPL", "shares": "1"})
        assert response.status_code == 422

    @pytest.mark.parametrize("shares", ["0", "-1", "0.0000001", "abc"])
    def test_invalid_shares(self, client: TestClient, shares: str) -> None:
        response = client.post(
            "/api/investments/holdings", json={"symbol": "AAPL", "shares": shares}
        )
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "shares"]

    def test_unavailable(self, client: TestClient, market_data: FakeMarketData) -> None:
        market_data.down = True
        response = client.post("/api/investments/holdings", json={"symbol": "AAPL", "shares": "1"})
        assert response.status_code == 503


class TestPortfolio:
    def test_empty(self, client: TestClient) -> None:
        assert portfolio(client) == {
            "total_eur": "0.00",
            "change_eur": None,
            "change_pct": None,
            "incomplete": False,
            "stale": False,
            "as_of": None,
            "holdings": [],
        }

    def test_totals_and_order(self, client: TestClient) -> None:
        add(client, "VOD.L", "100")  # 125 €, no change
        add(client, "SAN.MC", "200")  # 1000 €, no change
        add(client, "AAPL", "5")  # 1000 €, +0 €  (5 · 240 / 1.2 = 1000)
        body = portfolio(client)
        assert body["total_eur"] == "2125.00"
        assert body["change_eur"] == "0.00"
        assert body["change_pct"] == "0.00"
        assert [h["symbol"] for h in body["holdings"]] == ["AAPL", "SAN.MC", "VOD.L"]
        assert sum(Decimal(h["weight_pct"]) for h in body["holdings"]) == Decimal("100.00")
        assert body["stale"] is False
        assert body["incomplete"] is False

    def test_prices_are_cached(self, client: TestClient, market_data: FakeMarketData) -> None:
        add(client, "SAN.MC", "10")
        calls = len(market_data.quote_calls)
        portfolio(client)
        portfolio(client)
        assert len(market_data.quote_calls) == calls

    def test_cache_expires(self, client: TestClient, market_data: FakeMarketData) -> None:
        disable_cache(client, market_data)
        add(client, "SAN.MC", "10")
        market_data.set_price("SAN.MC", "EUR", "6", "5")
        assert portfolio(client)["total_eur"] == "60.00"

    def test_stale_fallback(self, client: TestClient, market_data: FakeMarketData) -> None:
        disable_cache(client, market_data)
        add(client, "AAPL", "2.5")
        market_data.down = True
        body = portfolio(client)
        assert body["stale"] is True
        assert body["as_of"] is not None
        assert body["total_eur"] == "500.00"
        assert body["holdings"][0]["stale"] is True
        assert body["holdings"][0]["price"] == "250"

    def test_symbol_that_lost_its_data_uses_last_known(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        disable_cache(client, market_data)
        add(client, "SAN.MC", "10")
        del market_data.prices["SAN.MC"]
        body = portfolio(client)
        assert body["stale"] is True
        assert body["holdings"][0]["value_eur"] == "50.00"

    def test_holding_without_any_price(self, client: TestClient) -> None:
        with Session(app_of(client).state.engine) as session:
            HoldingRepository(session).save(
                HoldingRecord(
                    symbol="GONE",
                    name="Gone Co",
                    exchange="Nowhere",
                    type=AssetType.EQUITY,
                    currency="GBp",
                    shares=Decimal(1),
                )
            )
        add(client, "SAN.MC", "10")
        body = portfolio(client)
        assert body["incomplete"] is True
        assert body["total_eur"] == "50.00"
        gone = body["holdings"][-1]
        assert gone["symbol"] == "GONE"
        assert gone["currency"] == "GBP"
        assert gone["price"] is None
        assert gone["value_eur"] is None
        assert gone["weight_pct"] is None
        assert gone["price_as_of"] is None


class TestUpdate:
    def test_shares(self, client: TestClient) -> None:
        created = add(client, "SAN.MC", "10")
        response = client.put(
            f"/api/investments/holdings/{created['id']}", json={"shares": "20.123456"}
        )
        assert response.status_code == 200
        assert response.json()["shares"] == "20.123456"
        assert portfolio(client)["holdings"][0]["value_eur"] == "100.62"

    def test_not_found(self, client: TestClient) -> None:
        response = client.put("/api/investments/holdings/99", json={"shares": "1"})
        assert response.status_code == 404

    def test_invalid(self, client: TestClient) -> None:
        created = add(client, "SAN.MC", "10")
        response = client.put(f"/api/investments/holdings/{created['id']}", json={"shares": "0"})
        assert response.status_code == 422


class TestDelete:
    def test_delete(self, client: TestClient) -> None:
        created = add(client, "SAN.MC", "10")
        assert client.delete(f"/api/investments/holdings/{created['id']}").status_code == 204
        assert portfolio(client)["holdings"] == []
        assert client.delete(f"/api/investments/holdings/{created['id']}").status_code == 404
