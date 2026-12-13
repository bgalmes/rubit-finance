from datetime import date
from decimal import Decimal

import pytest
from fakes import FakeListingFinder, FakeMarketData

from rubit.domain import AssetType
from rubit.market import MarketDataUnavailable
from rubit.market.resolver import Product, resolve, search_name

DAY = date(2026, 3, 2)


@pytest.fixture
def market() -> FakeMarketData:
    return FakeMarketData()


@pytest.fixture
def finder() -> FakeListingFinder:
    return FakeListingFinder()


def product(key: str, name: str, **kwargs: object) -> Product:
    return Product(key=key, name=name, crypto=False, **kwargs)  # pyright: ignore[reportArgumentType]


def test_search_name() -> None:
    assert search_name("MSCI ACWI (Acc)") == "MSCI ACWI"
    assert search_name("ARM (ADR)") == "ARM"
    assert search_name("SAP") == "SAP"


def test_crypto_maps_to_its_euro_pair(market: FakeMarketData, finder: FakeListingFinder) -> None:
    market.set_price("BTC-EUR", "EUR", "90000")
    found = resolve([Product("BTC", "Bitcoin", crypto=True)], market, finder)["BTC"]
    assert found.proposed is not None
    assert (found.proposed.symbol, found.proposed.type) == ("BTC-EUR", AssetType.CRYPTOCURRENCY)
    assert finder.calls == []


def test_isin_search_prefers_german_listings_over_isin_ones(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    for symbol in ("DE000A.SG", "ACME.F", "ACME.DE"):
        market.add(symbol, "Acme", "EUR", "10")
    market.isins["DE000A"] = ["DE000A.SG", "ACME.F", "ACME.DE"]
    found = resolve([product("DE000A", "Acme")], market, finder)["DE000A"]
    assert [c.symbol for c in found.candidates] == ["ACME.DE", "ACME.F", "DE000A.SG"]


def test_name_search_when_the_isin_only_gives_the_home_listing(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("NVDA", "NVIDIA Corporation", "USD", "200")
    market.add("NVD.DE", "NVIDIA Corporation", "EUR", "180")
    market.isins["US67"] = ["NVDA"]
    found = resolve([product("US67", "NVIDIA")], market, finder)["US67"]
    assert found.proposed is not None
    assert found.proposed.symbol == "NVD.DE"
    assert [c.symbol for c in found.candidates] == ["NVD.DE", "NVDA"]
    assert finder.calls == []


def test_openfigi_when_searches_find_no_euro_listing(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("ARM", "Arm Holdings", "USD", "150")
    market.set_price("O9T.F", "EUR", "130")
    market.isins["US04"] = ["ARM"]
    finder.found["US04"] = ["O9T.DE", "O9T.F"]  # no data for the first
    found = resolve([product("US04", "ARM (ADR)")], market, finder)["US04"]
    assert found.proposed is not None
    assert found.proposed.symbol == "O9T.F"
    assert finder.calls == [["US04"]]


def test_home_listing_as_a_last_resort(market: FakeMarketData, finder: FakeListingFinder) -> None:
    market.add("BA.L", "BAE Systems", "GBp", "2000")
    market.isins["GB00"] = ["BA.L"]
    found = resolve([product("GB00", "Nothing")], market, finder)["GB00"]
    assert found.proposed is not None
    assert (found.proposed.symbol, found.proposed.price) == ("BA.L", Decimal(20))


def test_nothing_found(market: FakeMarketData, finder: FakeListingFinder) -> None:
    found = resolve([product("XS00", "Ghost")], market, finder)["XS00"]
    assert (found.proposed, found.candidates) == (None, ())


def test_a_listing_with_the_wrong_price_is_passed_over(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("WRONG.DE", "Acme Spin-off", "EUR", "2")
    market.add("ACME.F", "Acme", "EUR", "100")
    market.closes[("WRONG.DE", DAY)] = Decimal(2)
    market.closes[("ACME.F", DAY)] = Decimal(101)
    wanted = product("US00", "Acme", traded_on=DAY, price_eur=Decimal(100))
    found = resolve([wanted], market, finder)["US00"]
    assert found.proposed is not None
    assert found.proposed.symbol == "ACME.F"
    assert found.price_diff == Decimal("0.01")
    assert not found.price_mismatch


def test_the_best_listing_is_flagged_when_no_price_matches(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("ACME", "Acme", "USD", "100")
    market.isins["US00"] = ["ACME"]
    market.closes[("ACME", DAY)] = Decimal(150)
    market.fx_rates[("USD", DAY)] = Decimal("1.25")
    wanted = product("US00", "Zzz", traded_on=DAY, price_eur=Decimal(100))
    found = resolve([wanted], market, finder)["US00"]
    assert found.price_diff == Decimal("0.2")
    assert found.price_mismatch


def test_one_failing_quote_doesnt_hide_the_others(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("BAD.DE", "Acme", "EUR", "1")
    market.add("ACME.F", "Acme", "EUR", "1")
    market.broken.add("BAD.DE")
    found = resolve([product("US00", "Acme")], market, finder)["US00"]
    assert [c.symbol for c in found.candidates] == ["ACME.F"]


def test_yahoo_being_down_is_reported(market: FakeMarketData, finder: FakeListingFinder) -> None:
    market.down = True
    with pytest.raises(MarketDataUnavailable):
        resolve([product("US00", "Acme")], market, finder)


def test_a_listing_already_held_is_proposed(
    market: FakeMarketData, finder: FakeListingFinder
) -> None:
    market.add("ACME", "Acme", "USD", "100")
    market.add("ACME.DE", "Acme", "EUR", "80")
    market.isins["US00"] = ["ACME"]
    found = resolve([product("US00", "Acme")], market, finder, prefer={"ACME"})["US00"]
    assert found.proposed is not None
    assert found.proposed.symbol == "ACME"
