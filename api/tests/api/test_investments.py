from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
from fakes import FakeMarketData
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlmodel import Session

from rubit.domain import AssetType, OrderSide
from rubit.market import PriceService
from rubit.persistence import (
    AssetRecord,
    AssetRepository,
    OrderRecord,
    OrderRepository,
    create_db_engine,
)

Payload = dict[str, Any]


@pytest.fixture(autouse=True)
def assets(market_data: FakeMarketData) -> None:
    market_data.add("AAPL", "Apple Inc.", "USD", "250", "240")
    market_data.add("SAN.MC", "Banco Santander", "EUR", "5", "5", exchange="Madrid")
    market_data.add("VOD.L", "Vodafone Group", "GBp", "100", "100", exchange="London")
    market_data.add("VOO", "Vanguard S&P 500 ETF", "USD", "500", type=AssetType.ETF)
    market_data.set_price("EURUSD=X", "USD", "1.25", "1.20")
    market_data.set_price("EURGBP=X", "GBP", "0.8", "0.8")


ORDERS = "/api/investments/orders"


def order_payload(
    symbol: str,
    shares: str = "1",
    price: str = "10",
    fx_rate: str = "1",
    day: str = "2026-01-15",
    side: str = "buy",
) -> Payload:
    return {
        "symbol": symbol,
        "side": side,
        "date": day,
        "price": price,
        "fx_rate": fx_rate,
        "shares": shares,
    }


def place(client: TestClient, symbol: str, shares: str, **kwargs: Any) -> Payload:
    response = client.post(ORDERS, json=order_payload(symbol, shares, **kwargs))
    assert response.status_code == 201, response.text
    return response.json()


def sell(client: TestClient, symbol: str, shares: str, **kwargs: Any) -> Payload:
    return place(client, symbol, shares, side="sell", **kwargs)


def holding(client: TestClient, symbol: str) -> Payload:
    return next(h for h in portfolio(client)["holdings"] if h["symbol"] == symbol)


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


class TestCreateOrder:
    def test_buy(self, client: TestClient) -> None:
        body = place(client, "aapl", "2.5", price="200", fx_rate="1.25")
        assert body == {
            "id": body["id"],
            "symbol": "AAPL",
            "name": "Apple Inc.",
            "type": "EQUITY",
            "side": "buy",
            "date": "2026-01-15",
            "shares": "2.5",
            "price": "200",
            "currency": "USD",
            "fx_rate": "1.25",
            "value_eur": "400.00",
            "fee_eur": "0",
            "tax_eur": "0",
        }

    def test_fee_and_tax_add_to_the_cost(self, client: TestClient) -> None:
        payload = order_payload("SAN.MC", "10", price="5") | {"fee_eur": "1", "tax_eur": "0.1"}
        assert client.post(ORDERS, json=payload).status_code == 201
        found = holding(client, "SAN.MC")
        assert found["invested_eur"] == "51.10"
        assert found["avg_price"] == "5.000000"
        assert found["pnl_eur"] == "-1.10"

    def test_ten_share_decimals_and_free_units(self, client: TestClient) -> None:
        body = place(client, "SAN.MC", "0.0000000001", price="0")
        assert Decimal(body["shares"]) == Decimal("0.0000000001")
        assert holding(client, "SAN.MC")["invested_eur"] == "0.00"

    def test_shares_are_required(self, client: TestClient) -> None:
        payload = order_payload("AAPL")
        del payload["shares"]
        response = client.post(ORDERS, json=payload)
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "shares"]

    def test_value_is_not_accepted(self, client: TestClient) -> None:
        payload = order_payload("AAPL") | {"value_eur": "100"}
        assert client.post(ORDERS, json=payload).status_code == 422

    def test_minor_unit_asset_uses_major_currency(self, client: TestClient) -> None:
        assert place(client, "VOD.L", "100", price="1.1", fx_rate="0.8")["currency"] == "GBP"

    def test_future_date(self, client: TestClient) -> None:
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        response = client.post(ORDERS, json=order_payload("AAPL", "1", day=tomorrow))
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "date"]

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("shares", "0"),
            ("shares", "-1"),
            ("shares", "0.00000000001"),
            ("shares", "abc"),
            ("price", "-1"),
            ("fee_eur", "-1"),
            ("tax_eur", "-0.1"),
            ("fx_rate", "0"),
            ("side", "hold"),
        ],
    )
    def test_invalid(self, client: TestClient, field: str, value: str) -> None:
        payload = order_payload("AAPL", "1") | {field: value}
        response = client.post(ORDERS, json=payload)
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", field]

    def test_unknown_symbol(self, client: TestClient) -> None:
        response = client.post(ORDERS, json=order_payload("NOPE", "1"))
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "symbol"]

    def test_symbol_without_price(self, client: TestClient, market_data: FakeMarketData) -> None:
        del market_data.prices["AAPL"]
        assert client.post(ORDERS, json=order_payload("AAPL", "1")).status_code == 422

    def test_unavailable_for_a_new_asset(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        market_data.down = True
        assert client.post(ORDERS, json=order_payload("AAPL", "1")).status_code == 503

    def test_known_asset_needs_no_market_data(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        place(client, "AAPL", "1")
        market_data.down = True
        place(client, "AAPL", "1")

    def test_sell(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-01-10")
        body = sell(client, "SAN.MC", "4", price="6", day="2026-02-10")
        assert body["side"] == "sell"
        assert body["value_eur"] == "24.00"
        assert holding(client, "SAN.MC")["shares"] == "6"

    def test_sell_not_held(self, client: TestClient) -> None:
        response = client.post(ORDERS, json=order_payload("AAPL", "1", side="sell"))
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "symbol"]

    def test_oversell(self, client: TestClient) -> None:
        place(client, "SAN.MC", "3.5", day="2026-01-10")
        response = client.post(
            ORDERS, json=order_payload("SAN.MC", "4", side="sell", day="2026-02-10")
        )
        assert response.status_code == 422
        error = response.json()["detail"][0]
        assert error["loc"] == ["body", "shares"]
        assert error["msg"] == ("The sell on 2026-02-10 needs 4 shares, but only 3.5 are held then")

    def test_sell_before_the_buy(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-03-10")
        response = client.post(
            ORDERS, json=order_payload("SAN.MC", "1", side="sell", day="2026-02-10")
        )
        assert response.status_code == 422

    def test_sell_on_the_buy_day(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-03-10")
        sell(client, "SAN.MC", "10", day="2026-03-10")

    def test_sell_after_selling_out(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-03-10")
        sell(client, "SAN.MC", "10", day="2026-03-11")
        response = client.post(
            ORDERS, json=order_payload("SAN.MC", "1", side="sell", day="2026-03-12")
        )
        assert response.status_code == 422


class TestListOrders:
    def test_newest_first_and_filter(self, client: TestClient) -> None:
        first = place(client, "SAN.MC", "10", day="2026-01-10")
        apple = place(client, "AAPL", "1", day="2026-02-10")
        sold = sell(client, "SAN.MC", "1", day="2026-02-10")
        response = client.get(ORDERS)
        assert response.status_code == 200
        assert [o["id"] for o in response.json()] == [sold["id"], apple["id"], first["id"]]
        filtered = client.get(ORDERS, params={"symbol": "san.mc"}).json()
        assert [o["id"] for o in filtered] == [sold["id"], first["id"]]
        assert client.get(ORDERS, params={"symbol": "NOPE"}).json() == []

    def test_sold_out_asset_keeps_its_orders(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-01-10")
        sell(client, "SAN.MC", "10", day="2026-01-11")
        assert len(client.get(ORDERS).json()) == 2
        assert portfolio(client)["holdings"] == []


class TestUpdateOrder:
    def update(self, client: TestClient, order_id: int, **kwargs: Any) -> Any:
        payload = order_payload("unused", **kwargs)
        del payload["symbol"], payload["side"]
        return client.put(f"{ORDERS}/{order_id}", json=payload)

    def test_update(self, client: TestClient) -> None:
        created = place(client, "AAPL", "1", price="200", fx_rate="1.25")
        response = self.update(
            client, created["id"], shares="2", price="100", fx_rate="1", day="2026-02-01"
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body["shares"], body["price"], body["fx_rate"], body["date"]) == (
            "2",
            "100",
            "1",
            "2026-02-01",
        )
        assert body["side"] == "buy"
        assert body["value_eur"] == "200.00"
        assert holding(client, "AAPL")["invested_eur"] == "200.00"

    def test_shrinking_a_buy_below_a_later_sell(self, client: TestClient) -> None:
        bought = place(client, "SAN.MC", "10", day="2026-01-10")
        sell(client, "SAN.MC", "8", day="2026-02-10")
        response = self.update(client, bought["id"], shares="5", day="2026-01-10")
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "shares"]
        assert holding(client, "SAN.MC")["shares"] == "2"

    def test_moving_a_buy_after_a_sell(self, client: TestClient) -> None:
        bought = place(client, "SAN.MC", "10", day="2026-01-10")
        sell(client, "SAN.MC", "8", day="2026-02-10")
        assert self.update(client, bought["id"], shares="10", day="2026-03-01").status_code == 422

    def test_growing_a_sell(self, client: TestClient) -> None:
        place(client, "SAN.MC", "10", day="2026-01-10")
        sold = sell(client, "SAN.MC", "8", day="2026-02-10")
        assert self.update(client, sold["id"], shares="10", day="2026-02-10").status_code == 200
        assert self.update(client, sold["id"], shares="11", day="2026-02-10").status_code == 422

    def test_not_found(self, client: TestClient) -> None:
        assert self.update(client, 99, shares="1").status_code == 404

    def test_symbol_and_side_cant_change(self, client: TestClient) -> None:
        created = place(client, "SAN.MC", "1")
        payload = order_payload("AAPL", "1")
        assert client.put(f"{ORDERS}/{created['id']}", json=payload).status_code == 422


class TestDeleteOrder:
    def test_delete(self, client: TestClient) -> None:
        first = place(client, "SAN.MC", "10", day="2026-01-10")
        place(client, "SAN.MC", "5", day="2026-01-11")
        assert client.delete(f"{ORDERS}/{first['id']}").status_code == 204
        assert holding(client, "SAN.MC")["shares"] == "5"
        assert client.delete(f"{ORDERS}/{first['id']}").status_code == 404

    def test_last_order_removes_the_asset(self, client: TestClient) -> None:
        created = place(client, "SAN.MC", "10")
        assert client.delete(f"{ORDERS}/{created['id']}").status_code == 204
        assert client.get(ORDERS).json() == []
        with Session(app_of(client).state.engine) as session:
            assert AssetRepository(session).get_by_symbol("SAN.MC") is None

    def test_deleting_a_buy_a_sell_needs(self, client: TestClient) -> None:
        bought = place(client, "SAN.MC", "10", day="2026-01-10")
        sell(client, "SAN.MC", "8", day="2026-02-10")
        response = client.delete(f"{ORDERS}/{bought['id']}")
        assert response.status_code == 409
        assert response.json()["detail"] == (
            "Can't delete this order: the sell on 2026-02-10 needs 8 shares, "
            "but only 0 are held then"
        )
        assert len(client.get(ORDERS).json()) == 2


class TestQuote:
    def test_quote(self, client: TestClient) -> None:
        response = client.get("/api/investments/quote", params={"symbol": "aapl"})
        assert response.status_code == 200
        assert response.json() == {
            "symbol": "AAPL",
            "currency": "USD",
            "price": "250",
            "stale": False,
        }

    def test_minor_unit(self, client: TestClient) -> None:
        body = client.get("/api/investments/quote", params={"symbol": "VOD.L"}).json()
        assert (body["currency"], body["price"]) == ("GBP", "1")

    def test_unknown(self, client: TestClient) -> None:
        response = client.get("/api/investments/quote", params={"symbol": "NOPE"})
        assert response.status_code == 404


class TestFxRate:
    def test_rate(self, client: TestClient, market_data: FakeMarketData) -> None:
        market_data.fx_rates[("USD", date(2026, 3, 5))] = Decimal("1.08")
        response = client.get(
            "/api/investments/fx", params={"currency": "USD", "date": "2026-03-05"}
        )
        assert response.status_code == 200
        assert response.json() == {"currency": "USD", "date": "2026-03-05", "rate": "1.08"}

    def test_minor_unit(self, client: TestClient, market_data: FakeMarketData) -> None:
        market_data.fx_rates[("GBP", date(2026, 3, 5))] = Decimal("0.85")
        response = client.get(
            "/api/investments/fx", params={"currency": "GBp", "date": "2026-03-05"}
        )
        assert response.json()["currency"] == "GBP"

    def test_not_found(self, client: TestClient) -> None:
        response = client.get(
            "/api/investments/fx", params={"currency": "USD", "date": "2026-03-05"}
        )
        assert response.status_code == 404

    def test_unavailable(self, client: TestClient, market_data: FakeMarketData) -> None:
        market_data.down = True
        response = client.get(
            "/api/investments/fx", params={"currency": "USD", "date": "2026-03-05"}
        )
        assert response.status_code == 503


class TestPortfolio:
    def test_empty(self, client: TestClient) -> None:
        assert portfolio(client) == {
            "total_eur": "0.00",
            "change_eur": None,
            "change_pct": None,
            "invested_eur": "0.00",
            "pnl_eur": None,
            "pnl_pct": None,
            "incomplete": False,
            "stale": False,
            "as_of": None,
            "holdings": [],
        }

    def test_holding(self, client: TestClient) -> None:
        place(client, "AAPL", "2", price="200", fx_rate="1.25", day="2026-01-10")  # 320 €
        place(client, "AAPL", "3", price="225", fx_rate="1.125", day="2026-02-10")  # 600 €
        sell(client, "AAPL", "2.5", price="260", fx_rate="1.3", day="2026-03-10")
        body = holding(client, "AAPL")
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
        assert body["avg_price"] == "215.000000"  # (400 + 675) / 5
        assert body["invested_eur"] == "460.00"  # (320 + 600) / 2
        assert body["pnl_eur"] == "40.00"
        assert body["pnl_pct"] == "8.70"
        assert body["stale"] is False
        assert body["price_as_of"] is not None

    def test_minor_unit_asset_is_shown_in_major_unit(self, client: TestClient) -> None:
        place(client, "VOD.L", "100", price="1.2", fx_rate="0.8")
        body = holding(client, "VOD.L")
        assert body["currency"] == "GBP"
        assert body["price"] == "1"
        assert body["value_eur"] == "125.00"
        assert body["invested_eur"] == "150.00"
        assert body["pnl_eur"] == "-25.00"

    def test_totals_and_order(self, client: TestClient) -> None:
        place(client, "VOD.L", "100", price="1", fx_rate="0.8")  # 125 €, cost 125 €
        place(client, "SAN.MC", "200", price="4")  # 1000 €, cost 800 €
        place(client, "AAPL", "5", price="250", fx_rate="1.25")  # 1000 €, cost 1000 €
        body = portfolio(client)
        assert body["total_eur"] == "2125.00"
        assert body["change_eur"] == "0.00"
        assert body["change_pct"] == "0.00"
        assert body["invested_eur"] == "1925.00"
        assert body["pnl_eur"] == "200.00"
        assert body["pnl_pct"] == "10.39"
        assert [h["symbol"] for h in body["holdings"]] == ["AAPL", "SAN.MC", "VOD.L"]
        assert sum(Decimal(h["weight_pct"]) for h in body["holdings"]) == Decimal("100.00")
        assert body["stale"] is False
        assert body["incomplete"] is False

    def test_sold_out_assets_are_not_priced(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        disable_cache(client, market_data)
        place(client, "SAN.MC", "10", day="2026-01-10")
        sell(client, "SAN.MC", "10", day="2026-01-11")
        calls = len(market_data.quote_calls)
        assert portfolio(client)["holdings"] == []
        assert len(market_data.quote_calls) == calls

    def test_prices_are_cached(self, client: TestClient, market_data: FakeMarketData) -> None:
        place(client, "SAN.MC", "10")
        portfolio(client)
        calls = len(market_data.quote_calls)
        portfolio(client)
        portfolio(client)
        assert len(market_data.quote_calls) == calls

    def test_cache_expires(self, client: TestClient, market_data: FakeMarketData) -> None:
        disable_cache(client, market_data)
        place(client, "SAN.MC", "10")
        market_data.set_price("SAN.MC", "EUR", "6", "5")
        assert portfolio(client)["total_eur"] == "60.00"

    def test_stale_fallback(self, client: TestClient, market_data: FakeMarketData) -> None:
        disable_cache(client, market_data)
        place(client, "AAPL", "2.5")
        portfolio(client)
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
        place(client, "SAN.MC", "10")
        del market_data.prices["SAN.MC"]
        body = portfolio(client)
        assert body["stale"] is True
        assert body["holdings"][0]["value_eur"] == "50.00"

    def test_holding_without_any_price(self, client: TestClient) -> None:
        with Session(app_of(client).state.engine) as session:
            asset = AssetRepository(session).save(
                AssetRecord(
                    symbol="GONE",
                    name="Gone Co",
                    exchange="Nowhere",
                    type=AssetType.EQUITY,
                    currency="GBp",
                )
            )
            assert asset.id is not None
            OrderRepository(session).save(
                OrderRecord(
                    asset_id=asset.id,
                    side=OrderSide.BUY,
                    date=date(2026, 1, 1),
                    shares=Decimal(1),
                    price=Decimal(2),
                    fx_rate=Decimal("0.8"),
                )
            )
        place(client, "SAN.MC", "10", price="5")
        body = portfolio(client)
        assert body["incomplete"] is True
        assert body["total_eur"] == "50.00"
        assert body["invested_eur"] == "52.50"
        assert body["pnl_eur"] == "0.00"
        gone = body["holdings"][-1]
        assert gone["symbol"] == "GONE"
        assert gone["currency"] == "GBP"
        assert gone["price"] is None
        assert gone["value_eur"] is None
        assert gone["weight_pct"] is None
        assert gone["invested_eur"] == "2.50"
        assert gone["pnl_eur"] is None
        assert gone["price_as_of"] is None


def test_legacy_holdings_table_is_dropped(tmp_path: Path) -> None:
    path = tmp_path / "rubit.db"
    legacy = create_engine(f"sqlite:///{path}")
    with legacy.begin() as connection:
        connection.execute(text("CREATE TABLE holdings (id INTEGER PRIMARY KEY, symbol TEXT)"))
    legacy.dispose()
    engine = create_db_engine(path)
    assert "holdings" not in inspect(engine).get_table_names()
    assert {"assets", "market_orders"} <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_upgrading_a_database_keeps_its_orders(tmp_path: Path) -> None:
    path = tmp_path / "rubit.db"
    old = create_engine(f"sqlite:///{path}")
    with old.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE assets (id INTEGER PRIMARY KEY, symbol VARCHAR NOT NULL UNIQUE,"
                " name VARCHAR NOT NULL, exchange VARCHAR NOT NULL, type VARCHAR NOT NULL,"
                " currency VARCHAR NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE market_orders (id INTEGER PRIMARY KEY, asset_id INTEGER NOT NULL,"
                " side VARCHAR NOT NULL, date DATE NOT NULL, shares VARCHAR NOT NULL,"
                " price VARCHAR NOT NULL, fx_rate VARCHAR NOT NULL, created_at DATETIME NOT NULL)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO assets VALUES (1, 'SAN.MC', 'Santander', 'Madrid', 'EQUITY', 'EUR',"
                " '2026-01-01 00:00:00')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO market_orders VALUES (1, 1, 'BUY', '2026-01-02', '2', '5', '1',"
                " '2026-01-02 00:00:00')"
            )
        )
    old.dispose()

    engine = create_db_engine(path)
    with Session(engine) as session:
        asset = AssetRepository(session).all()[0]
        order = OrderRepository(session).all()[0]
        assert (asset.isin, asset.unlisted) == (None, False)
        assert (order.shares, order.fee_eur, order.tax_eur) == (2, 0, 0)
    assert "order_external_ids" in inspect(engine).get_table_names()
    engine.dispose()
