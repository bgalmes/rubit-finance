from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from fakes import FakeListingFinder, FakeMarketData
from fastapi.testclient import TestClient
from tr_csv import export, row

from rubit.domain import AssetType

PREVIEW = "/api/investments/import/preview"
IMPORT = "/api/investments/import"
ORDERS = "/api/investments/orders"

Payload = dict[str, Any]

SAP = {"symbol": "DE0007164600", "name": "SAP"}
NVIDIA = {"symbol": "US67066G1040", "name": "NVIDIA"}
GHOST = {"symbol": "XS0000000001", "name": "Ghost"}
BTC = {"symbol": "BTC", "name": "Bitcoin", "asset_class": "CRYPTO"}


@pytest.fixture(autouse=True)
def market(market_data: FakeMarketData) -> None:
    market_data.add("SAP.DE", "SAP SE", "EUR", "150", exchange="XETRA")
    market_data.add("NVDA", "NVIDIA Corporation", "USD", "200")
    market_data.add("NVD.DE", "NVIDIA Corporation", "EUR", "170", exchange="XETRA")
    market_data.add("BTC-EUR", "Bitcoin EUR", "EUR", "90000", type=AssetType.CRYPTOCURRENCY)
    market_data.isins[SAP["symbol"]] = ["SAP.DE"]
    market_data.isins[NVIDIA["symbol"]] = ["NVDA"]
    market_data.set_price("EURUSD=X", "USD", "1.25")


def preview(client: TestClient, content: str) -> Payload:
    response = client.post(PREVIEW, json={"content": content})
    assert response.status_code == 200, response.text
    return response.json()


def run(client: TestClient, content: str, *choices: tuple[str, str, str | None]) -> Payload:
    products = [{"key": key, "action": action, "symbol": s} for key, action, s in choices]
    response = client.post(IMPORT, json={"content": content, "products": products})
    assert response.status_code == 200, response.text
    return response.json()


def holdings(client: TestClient) -> dict[str, Payload]:
    response = client.get("/api/investments")
    return {h["symbol"]: h for h in response.json()["holdings"]}


def orders(client: TestClient) -> list[Payload]:
    return client.get(ORDERS).json()


def buy_by_hand(client: TestClient, symbol: str, shares: str, price: str = "100") -> None:
    payload = {
        "symbol": symbol,
        "side": "buy",
        "date": "2026-01-02",
        "price": price,
        "fx_rate": "1",
        "shares": shares,
    }
    assert client.post(ORDERS, json=payload).status_code == 201


class TestPreview:
    def test_products_and_warnings(
        self, client: TestClient, listing_finder: FakeListingFinder
    ) -> None:
        content = export(
            row(**SAP, shares="2", price="150", id="a"),
            row(**NVIDIA, price="170", id="b"),
            row(**GHOST, id="c"),
            row(asset_class="BOND", name="Bond 2030", id="d"),
            row(category="CASH", type="DIVIDEND", id="e"),
        )
        body = preview(client, content)
        sap, nvidia, ghost = body["products"]
        assert (sap["symbol"], sap["new_orders"], sap["type"]) == ("SAP.DE", 1, "EQUITY")
        assert nvidia["symbol"] == "NVD.DE"
        assert [c["symbol"] for c in nvidia["candidates"]] == ["NVD.DE", "NVDA"]
        assert (ghost["symbol"], ghost["candidates"]) == (None, [])
        assert listing_finder.calls == [[GHOST["symbol"]]]
        assert body["warnings"] == [{"kind": "bonds", "products": ["Bond 2030"]}]
        assert body["cash_rows"] == 1
        assert orders(client) == []

    def test_a_price_far_from_the_market_is_flagged(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        market_data.closes[("SAP.DE", date(2026, 1, 5))] = Decimal(200)
        [sap] = preview(client, export(row(**SAP, price="100")))["products"]
        assert (sap["price_mismatch"], sap["price_diff_pct"]) == (True, "100.00")

    def test_hand_entered_orders_and_oversells(self, client: TestClient) -> None:
        buy_by_hand(client, "SAP.DE", "1")
        content = export(row(**SAP, type="SELL", shares="-3", price="150"))
        body = preview(client, content)
        assert body["manual_orders"] == {"SAP.DE": 1}
        assert "needs 3 shares" in body["products"][0]["oversold"]

    def test_unreadable_file(self, client: TestClient) -> None:
        response = client.post(PREVIEW, json={"content": "a,b\n1,2\n"})
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"] == ["body", "content"]


class TestImport:
    def test_orders_with_fees(self, client: TestClient) -> None:
        content = export(row(**SAP, shares="2", price="100", fee="-1", tax="-0.2", id="a"))
        result = run(client, content, (SAP["symbol"], "import", "SAP.DE"))
        assert result == {
            "imported_orders": 1,
            "already_imported": 0,
            "replaced_orders": 0,
            "failures": [],
        }
        [order] = orders(client)
        assert (order["symbol"], order["name"], order["currency"]) == ("SAP.DE", "SAP SE", "EUR")
        assert (order["fee_eur"], order["tax_eur"]) == ("1", "0.2")
        assert holdings(client)["SAP.DE"]["invested_eur"] == "201.20"

    def test_importing_again_adds_nothing(self, client: TestClient) -> None:
        content = export(row(**SAP, id="a"))
        choice = (SAP["symbol"], "import", "SAP.DE")
        run(client, content, choice)
        result = run(client, content, choice)
        assert (result["imported_orders"], result["already_imported"]) == (0, 1)
        assert len(orders(client)) == 1
        [sap] = preview(client, content)["products"]
        assert (sap["asset_symbol"], sap["new_orders"], sap["imported_orders"]) == ("SAP.DE", 0, 1)

    def test_a_deleted_order_can_be_imported_again(self, client: TestClient) -> None:
        content = export(row(**SAP, id="a"))
        choice = (SAP["symbol"], "import", "SAP.DE")
        run(client, content, choice)
        assert client.delete(f"{ORDERS}/{orders(client)[0]['id']}").status_code == 204
        assert run(client, content, choice)["imported_orders"] == 1

    def test_skipped_products(self, client: TestClient) -> None:
        content = export(row(**SAP, id="a"), row(**NVIDIA, id="b"))
        result = run(client, content, (SAP["symbol"], "skip", "SAP.DE"))
        assert result["imported_orders"] == 0
        assert orders(client) == []

    @pytest.mark.parametrize(("action", "shares"), [("import", "3"), ("replace", "2")])
    def test_hand_entered_orders(self, client: TestClient, action: str, shares: str) -> None:
        buy_by_hand(client, "SAP.DE", "1")
        content = export(row(**SAP, shares="2", id="a"))
        result = run(client, content, (SAP["symbol"], action, "SAP.DE"))
        assert result["replaced_orders"] == (1 if action == "replace" else 0)
        assert holdings(client)["SAP.DE"]["shares"] == shares

    def test_a_listing_in_another_currency(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        market_data.fx_rates[("USD", date(2026, 1, 5))] = Decimal("1.2")
        run(client, export(row(**NVIDIA, price="100")), (NVIDIA["symbol"], "import", "NVDA"))
        [order] = orders(client)
        assert (order["price"], order["fx_rate"], order["value_eur"]) == ("120.0", "1.2", "100.00")

    def test_units_sent_out_are_priced_by_the_market(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        market_data.closes[("BTC-EUR", date(2026, 2, 1))] = Decimal(80000)
        content = export(
            row(**BTC, shares="0.5", price="70000", id="a"),
            row(
                **BTC,
                category="DELIVERY",
                type="FREE_DELIVERY",
                shares="-0.1",
                price="",
                at="2026-02-01T10:00:00Z",
                id="b",
            ),
        )
        [bitcoin] = preview(client, content)["products"]
        assert (bitcoin["symbol"], bitcoin["estimated_orders"]) == ("BTC-EUR", 1)
        run(client, content, ("BTC", "import", "BTC-EUR"))
        assert orders(client)[0]["price"] == "80000"
        assert holdings(client)["BTC-EUR"]["shares"] == "0.4"

    def test_an_oversell_leaves_only_that_product_out(self, client: TestClient) -> None:
        content = export(row(**SAP, type="SELL", shares="-1", id="a"), row(**NVIDIA, id="b"))
        result = run(
            client,
            content,
            (SAP["symbol"], "import", "SAP.DE"),
            (NVIDIA["symbol"], "import", "NVD.DE"),
        )
        assert result["imported_orders"] == 1
        assert [f["name"] for f in result["failures"]] == ["SAP"]
        assert [o["symbol"] for o in orders(client)] == ["NVD.DE"]

    def test_unknown_symbol(self, client: TestClient) -> None:
        result = run(client, export(row(**SAP)), (SAP["symbol"], "import", "NOPE"))
        assert result["failures"][0]["reason"] == "No market data found for NOPE"

    def test_an_outage_imports_nothing(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        market_data.down = True
        response = client.post(
            IMPORT,
            json={
                "content": export(row(**SAP)),
                "products": [{"key": SAP["symbol"], "action": "import", "symbol": "SAP.DE"}],
            },
        )
        assert response.status_code == 503
        assert orders(client) == []


class TestUnlisted:
    def import_ghost(self, client: TestClient) -> None:
        content = export(
            row(**GHOST, shares="4", price="10", id="a"),
            row(**GHOST, shares="1", price="12", at="2026-02-01T10:00:00Z", id="b"),
        )
        assert run(client, content, (GHOST["symbol"], "import", None))["imported_orders"] == 2

    def test_valued_at_the_last_order_price(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        self.import_ghost(client)
        body = client.get("/api/investments").json()
        [ghost] = body["holdings"]
        assert (ghost["symbol"], ghost["unlisted"]) == (GHOST["symbol"], True)
        assert (ghost["price"], ghost["value_eur"]) == ("12", "60.00")
        assert (body["stale"], body["incomplete"]) == (False, False)
        assert market_data.quote_calls == []
        quote = client.get("/api/investments/quote", params={"symbol": GHOST["symbol"]}).json()
        assert (quote["price"], quote["currency"]) == ("12", "EUR")

    def test_setting_a_symbol_converts_the_orders(
        self, client: TestClient, market_data: FakeMarketData
    ) -> None:
        self.import_ghost(client)
        market_data.fx_rates[("USD", date(2026, 1, 5))] = Decimal("1.25")
        market_data.fx_rates[("USD", date(2026, 2, 1))] = Decimal("1.5")
        url = f"/api/investments/assets/{GHOST['symbol']}/symbol"
        response = client.put(url, json={"symbol": "nvda"})
        assert response.status_code == 200, response.text
        newest, oldest = orders(client)
        assert (oldest["symbol"], oldest["currency"]) == ("NVDA", "USD")
        assert Decimal(oldest["price"]) == Decimal("12.5")
        assert (Decimal(newest["price"]), newest["value_eur"]) == (Decimal(18), "12.00")
        found = holdings(client)["NVDA"]
        assert (found["unlisted"], found["invested_eur"]) == (False, "52.00")
        # A second import still knows which asset the product is.
        [product] = preview(client, export(row(**GHOST, id="z")))["products"]
        assert product["asset_symbol"] == "NVDA"

    def test_rejected_symbols(self, client: TestClient) -> None:
        self.import_ghost(client)
        buy_by_hand(client, "SAP.DE", "1")
        url = f"/api/investments/assets/{GHOST['symbol']}/symbol"
        for symbol in ("NOPE", "SAP.DE", "NVDA"):  # NVDA: no rate for those days
            response = client.put(url, json={"symbol": symbol})
            assert response.status_code == 422, symbol
        assert holdings(client)[GHOST["symbol"]]["unlisted"] is True
        listed = client.put("/api/investments/assets/SAP.DE/symbol", json={"symbol": "NVDA"})
        assert listed.status_code == 409
