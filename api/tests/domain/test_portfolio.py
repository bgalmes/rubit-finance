from decimal import Decimal

from rubit.domain import (
    Holding,
    Quote,
    fx_symbol,
    major_currency,
    normalize_quote,
    value_portfolio,
)

D = Decimal


def quote(symbol: str, currency: str, price: str, previous: str | None = None) -> Quote:
    return Quote(symbol, currency, D(price), None if previous is None else D(previous))


def holding(symbol: str, shares: str, cost: str = "0") -> Holding:
    return Holding(symbol=symbol, shares=D(shares), cost_eur=D(cost))


class TestCurrencies:
    def test_major_currency(self) -> None:
        assert major_currency("GBp") == "GBP"
        assert major_currency("ZAc") == "ZAR"
        assert major_currency("ILA") == "ILS"
        assert major_currency("USD") == "USD"

    def test_fx_symbol(self) -> None:
        assert fx_symbol("EUR") is None
        assert fx_symbol("USD") == "EURUSD=X"
        assert fx_symbol("GBp") == "EURGBP=X"

    def test_normalize_minor_units(self) -> None:
        assert normalize_quote(quote("VOD.L", "GBp", "115.5", "110")) == quote(
            "VOD.L", "GBP", "1.155", "1.1"
        )

    def test_normalize_without_previous_close(self) -> None:
        assert normalize_quote(quote("VOD.L", "GBp", "100")) == quote("VOD.L", "GBP", "1")

    def test_normalize_major_unit_is_unchanged(self) -> None:
        original = quote("AAPL", "USD", "200")
        assert normalize_quote(original) is original


class TestValuePortfolio:
    def test_eur_asset(self) -> None:
        result = value_portfolio(
            [holding("SAN.MC", "10")], {"SAN.MC": quote("SAN.MC", "EUR", "5.125", "5")}
        )
        row = result.holdings[0]
        assert row.value_eur == D("51.25")
        assert row.previous_value_eur == D("50.00")
        assert row.change_eur == D("1.25")
        assert row.change_pct == D("2.50")
        assert row.weight_pct == D("100.00")
        assert result.total_eur == D("51.25")
        assert result.change_eur == D("1.25")
        assert result.change_pct == D("2.50")
        assert not result.incomplete

    def test_usd_asset_converts_with_fx_and_includes_fx_move(self) -> None:
        # Price unchanged in USD, but the euro strengthened from 1.00 to 1.25 USD.
        quotes = {
            "AAPL": quote("AAPL", "USD", "250", "250"),
            "EURUSD=X": quote("EURUSD=X", "USD", "1.25", "1.00"),
        }
        row = value_portfolio([holding("AAPL", "2")], quotes).holdings[0]
        assert row.value_eur == D("400.00")
        assert row.previous_value_eur == D("500.00")
        assert row.change_eur == D("-100.00")
        assert row.change_pct == D("-20.00")

    def test_minor_unit_asset(self) -> None:
        quotes = {
            "VOD.L": quote("VOD.L", "GBp", "100", "100"),
            "EURGBP=X": quote("EURGBP=X", "GBP", "0.8", "0.8"),
        }
        row = value_portfolio([holding("VOD.L", "100")], quotes).holdings[0]
        assert row.quote == quote("VOD.L", "GBP", "1", "1")
        assert row.value_eur == D("125.00")
        assert row.change_eur == D("0.00")

    def test_fractional_shares_round_half_up(self) -> None:
        quotes = {"X": quote("X", "EUR", "0.01")}
        assert value_portfolio([holding("X", "0.5")], quotes).total_eur == D("0.01")

    def test_weights_sorting_and_totals(self) -> None:
        quotes = {
            "A": quote("A", "EUR", "10", "10"),
            "B": quote("B", "EUR", "30", "20"),
            "C": quote("C", "EUR", "10", "10"),
        }
        result = value_portfolio([holding("A", "1"), holding("B", "1"), holding("C", "6")], quotes)
        assert [row.holding.symbol for row in result.holdings] == ["C", "B", "A"]
        assert [row.weight_pct for row in result.holdings] == [D("60.00"), D("30.00"), D("10.00")]
        assert result.total_eur == D("100.00")
        assert result.change_eur == D("10.00")
        assert result.change_pct == D("11.11")

    def test_equal_values_sort_by_symbol(self) -> None:
        quotes = {"B": quote("B", "EUR", "1"), "A": quote("A", "EUR", "1")}
        result = value_portfolio([holding("B", "1"), holding("A", "1")], quotes)
        assert [row.holding.symbol for row in result.holdings] == ["A", "B"]

    def test_missing_quote_is_left_out(self) -> None:
        quotes = {"A": quote("A", "EUR", "10", "10")}
        result = value_portfolio([holding("GONE", "5"), holding("A", "1")], quotes)
        assert result.incomplete
        assert result.total_eur == D("10.00")
        assert [row.holding.symbol for row in result.holdings] == ["A", "GONE"]
        missing = result.holdings[1]
        assert missing.quote is None
        assert missing.value_eur is None
        assert missing.change_eur is None
        assert missing.change_pct is None
        assert missing.weight_pct is None
        assert result.holdings[0].weight_pct == D("100.00")

    def test_missing_fx_rate_is_left_out(self) -> None:
        result = value_portfolio([holding("AAPL", "1")], {"AAPL": quote("AAPL", "USD", "200")})
        assert result.incomplete
        row = result.holdings[0]
        assert row.quote == quote("AAPL", "USD", "200")
        assert row.value_eur is None

    def test_zero_fx_rate_is_left_out(self) -> None:
        quotes = {"AAPL": quote("AAPL", "USD", "200"), "EURUSD=X": quote("EURUSD=X", "USD", "0")}
        assert value_portfolio([holding("AAPL", "1")], quotes).holdings[0].value_eur is None

    def test_no_previous_close_means_no_change(self) -> None:
        result = value_portfolio([holding("A", "1")], {"A": quote("A", "EUR", "10")})
        row = result.holdings[0]
        assert row.value_eur == D("10.00")
        assert row.previous_value_eur is None
        assert row.change_eur is None
        assert row.change_pct is None
        assert result.change_eur is None
        assert result.change_pct is None
        assert not result.incomplete

    def test_no_previous_fx_close_means_no_change(self) -> None:
        quotes = {
            "AAPL": quote("AAPL", "USD", "100", "90"),
            "EURUSD=X": quote("EURUSD=X", "USD", "1"),
        }
        row = value_portfolio([holding("AAPL", "1")], quotes).holdings[0]
        assert row.value_eur == D("100.00")
        assert row.change_eur is None

    def test_zero_previous_value_has_no_percentage(self) -> None:
        result = value_portfolio([holding("A", "1")], {"A": quote("A", "EUR", "10", "0")})
        assert result.holdings[0].change_eur == D("10.00")
        assert result.holdings[0].change_pct is None
        assert result.change_pct is None

    def test_partial_change_only_counts_holdings_with_both_values(self) -> None:
        quotes = {"A": quote("A", "EUR", "11", "10"), "B": quote("B", "EUR", "100")}
        result = value_portfolio([holding("A", "1"), holding("B", "1")], quotes)
        assert result.total_eur == D("111.00")
        assert result.change_eur == D("1.00")
        assert result.change_pct == D("10.00")

    def test_empty_portfolio(self) -> None:
        result = value_portfolio([], {})
        assert result.total_eur == D("0.00")
        assert result.change_eur is None
        assert result.change_pct is None
        assert not result.incomplete
        assert result.holdings == []

    def test_all_holdings_without_value_have_no_weight(self) -> None:
        result = value_portfolio([holding("A", "1")], {})
        assert result.total_eur == D("0.00")
        assert result.holdings[0].weight_pct is None


class TestUnrealizedGain:
    def test_holding_and_portfolio(self) -> None:
        quotes = {
            "A": quote("A", "EUR", "12"),
            "B": quote("B", "EUR", "5"),
        }
        result = value_portfolio([holding("A", "10", "100"), holding("B", "10", "60")], quotes)
        by_symbol = {row.holding.symbol: row for row in result.holdings}
        assert by_symbol["A"].cost_eur == D("100.00")
        assert by_symbol["A"].pnl_eur == D("20.00")
        assert by_symbol["A"].pnl_pct == D("20.00")
        assert by_symbol["B"].pnl_eur == D("-10.00")
        assert by_symbol["B"].pnl_pct == D("-16.67")
        assert result.invested_eur == D("160.00")
        assert result.pnl_eur == D("10.00")
        assert result.pnl_pct == D("6.25")

    def test_holdings_without_value_count_as_invested_only(self) -> None:
        quotes = {"A": quote("A", "EUR", "12")}
        result = value_portfolio([holding("A", "10", "100"), holding("GONE", "1", "50")], quotes)
        assert result.invested_eur == D("150.00")
        assert result.pnl_eur == D("20.00")
        assert result.pnl_pct == D("20.00")
        gone = result.holdings[-1]
        assert gone.cost_eur == D("50.00")
        assert gone.pnl_eur is None
        assert gone.pnl_pct is None

    def test_zero_cost_has_no_percentage(self) -> None:
        result = value_portfolio([holding("A", "1")], {"A": quote("A", "EUR", "10")})
        assert result.holdings[0].pnl_eur == D("10.00")
        assert result.holdings[0].pnl_pct is None
        assert result.pnl_pct is None

    def test_empty_portfolio(self) -> None:
        result = value_portfolio([], {})
        assert result.invested_eur == D("0.00")
        assert result.pnl_eur is None
        assert result.pnl_pct is None
