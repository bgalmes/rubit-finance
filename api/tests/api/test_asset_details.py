from datetime import date, timedelta
from decimal import Decimal
from typing import Any, cast

import pytest
from fakes import FakeMarketData
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from rubit.domain import AssetType, OrderSide, shift_months
from rubit.persistence import AssetRecord, AssetRepository, OrderRecord, OrderRepository

TODAY = date.today()


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def daily(price: str, days: int) -> list[tuple[date, Decimal]]:
    """The same close every day for the last ``days`` days."""
    return [(TODAY - timedelta(days=n), Decimal(price)) for n in range(days, -1, -1)]


@pytest.fixture(autouse=True)
def market(market_data: FakeMarketData) -> None:
    market_data.add("SAN.MC", "Banco Santander", "EUR", "6", "5", exchange="Madrid")
    market_data.add("AAPL", "Apple Inc.", "USD", "250", "240")
    market_data.add("NEW", "Newcomer", "EUR", "10")
    market_data.set_price("EURUSD=X", "USD", "1.25", "1.25")
    market_data.histories["SAN.MC"] = daily("5", 800)
    market_data.histories["AAPL"] = daily("200", 800)
    market_data.histories["EURUSD=X"] = daily("1.25", 810)
    market_data.histories["NEW"] = daily("10", 100)


def place(
    client: TestClient,
    symbol: str,
    shares: str,
    day: str,
    price: str = "4",
    fx_rate: str = "1",
    side: str = "buy",
) -> None:
    response = client.post(
        "/api/investments/orders",
        json={
            "symbol": symbol,
            "side": side,
            "date": day,
            "shares": shares,
            "price": price,
            "fx_rate": fx_rate,
        },
    )
    assert response.status_code == 201, response.text


def add_unlisted(client: TestClient) -> None:
    """An asset without market data, as a broker import leaves it."""
    with Session(cast(FastAPI, client.app).state.engine) as session:
        asset = AssetRepository(session).save(
            AssetRecord(
                symbol="XX0000000001",
                name="Unlisted fund",
                exchange="",
                type=AssetType.MUTUALFUND,
                currency="EUR",
                unlisted=True,
            )
        )
        assert asset.id is not None
        orders = OrderRepository(session)
        for days, price in ((10, "3"), (5, "4")):
            orders.save(
                OrderRecord(
                    asset_id=asset.id,
                    side=OrderSide.BUY,
                    date=TODAY - timedelta(days=days),
                    shares=Decimal(1),
                    price=Decimal(price),
                    fx_rate=Decimal(1),
                )
            )


def history(client: TestClient, symbol: str, **params: str) -> dict[str, Any]:
    response = client.get(f"/api/investments/assets/{symbol}/history", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def projection(client: TestClient, symbol: str, **params: str) -> dict[str, Any]:
    response = client.get(f"/api/investments/assets/{symbol}/projection", params=params)
    assert response.status_code == 200, response.text
    return response.json()


class TestHistory:
    def test_from_the_first_buy_ending_at_the_live_value(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", ago(3))
        body = history(client, "SAN.MC")
        assert body["range"] == "max"
        assert body["weekly"] is False
        assert [(p["date"], p["value_eur"], p["invested_eur"]) for p in body["points"]] == [
            (ago(3), "50.00", "40.00"),
            (ago(2), "50.00", "40.00"),
            (ago(1), "50.00", "40.00"),
            (ago(0), "60.00", "40.00"),
        ]

    def test_converts_to_eur(self, client: TestClient) -> None:
        place(client, "AAPL", "2", ago(1), price="100", fx_rate="1.25")
        points = history(client, "aapl")["points"]
        assert [p["value_eur"] for p in points] == ["320.00", "400.00"]

    def test_long_ranges_are_weekly(self, client: TestClient) -> None:
        place(client, "SAN.MC", "1", ago(750))
        body = history(client, "SAN.MC")
        assert body["weekly"] is True
        assert 108 <= len(body["points"]) <= 110
        assert body["points"][0]["date"] == ago(750)
        month = history(client, "SAN.MC", range="1m")
        assert month["weekly"] is False
        assert month["points"][0]["date"] == shift_months(TODAY, -1).isoformat()

    def test_sold_out(self, client: TestClient) -> None:
        place(client, "SAN.MC", "1", ago(2))
        place(client, "SAN.MC", "1", ago(1), side="sell")
        points = history(client, "SAN.MC")["points"]
        assert [p["value_eur"] for p in points] == ["5.00", "0.00", "0.00"]

    def test_unlisted_assets_use_their_order_prices(self, client: TestClient) -> None:
        add_unlisted(client)
        points = history(client, "XX0000000001")["points"]
        assert [p["value_eur"] for p in points] == ["3.00"] * 5 + ["8.00"] * 6

    def test_unknown_asset(self, client: TestClient) -> None:
        response = client.get("/api/investments/assets/NOPE/history")
        assert response.status_code == 404

    def test_yahoo_down(self, client: TestClient, market_data: FakeMarketData) -> None:
        place(client, "SAN.MC", "1", ago(2))
        market_data.down = True
        response = client.get("/api/investments/assets/SAN.MC/history")
        assert response.status_code == 503


class TestProjection:
    def test_scenarios_from_today(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", ago(3))
        body = projection(client, "SAN.MC", years="1", monthly="100")
        assert body["reason"] is None
        assert body["annual_return_pct"] == "0.00"
        assert body["volatility_pct"] == "0.00"
        assert body["capped"] is False
        assert body["history_from"] == ago(800)
        assert len(body["points"]) == 13
        assert body["points"][0]["date"] == ago(0)
        assert body["points"][0]["p50"] == "60.00"
        last = body["points"][-1]
        assert last["date"] == shift_months(TODAY, 12).isoformat()
        assert last["p10"] == last["p50"] == last["p90"] == last["contributed"] == "1260.00"

    def test_ten_years_by_default(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", ago(3))
        assert len(projection(client, "SAN.MC")["points"]) == 121

    @pytest.mark.parametrize(
        ("symbol", "reason"), [("NEW", "short_history"), ("XX0000000001", "unlisted")]
    )
    def test_without_scenarios(self, client: TestClient, symbol: str, reason: str) -> None:
        place(client, "NEW", "1", ago(1))
        add_unlisted(client)
        body = projection(client, symbol)
        assert body["reason"] == reason
        assert body["points"] == []

    def test_not_held(self, client: TestClient) -> None:
        place(client, "SAN.MC", "1", ago(2))
        place(client, "SAN.MC", "1", ago(1), side="sell")
        assert projection(client, "SAN.MC")["reason"] == "not_held"

    @pytest.mark.parametrize(
        "params",
        [{"years": "0"}, {"years": "31"}, {"monthly": "-1"}, {"monthly": "1000001"}],
    )
    def test_validation(self, client: TestClient, params: dict[str, str]) -> None:
        place(client, "SAN.MC", "1", ago(2))
        response = client.get("/api/investments/assets/SAN.MC/projection", params=params)
        assert response.status_code == 422

    def test_unknown_asset(self, client: TestClient) -> None:
        assert client.get("/api/investments/assets/NOPE/projection").status_code == 404

    def test_yahoo_down(self, client: TestClient, market_data: FakeMarketData) -> None:
        place(client, "SAN.MC", "1", ago(2))
        market_data.down = True
        response = client.get("/api/investments/assets/SAN.MC/projection")
        assert response.status_code == 503
