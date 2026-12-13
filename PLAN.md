# Rubit Finance

A local app to manage personal finances. Each module has its own objective and shows results computed from the data the user enters.

The **MVP** is the Mortgage and Investing modules plus the application stack. Sections marked as future are out of scope.

## Mortgage module (MVP)

Computes all the data of a mortgage from its conditions, so the user can compare loans with real data and decide on a loan they already pay (early amortizations, cancellation, ...).

### Restrictions

* French amortization system only.
* No external APIs: everything is computed with financial maths.
* Variable mortgages (future) can only be estimated.
* Amounts in EUR. UI in English only (i18n is set up for more languages).

### Configuration

The user enters, saves and compares mortgages. Fields always shown:

| Field               | Default      | Notes |
|---------------------|--------------|-------|
| Descriptive name    | `Mortgage N` | Optional. `N` is the next free number. |
| Interest rate (TIN) |              | Required. Nominal annual rate, in %. |
| Duration (years)    |              | Required. Whole years. |
| Payment frequency   | Monthly      | Required. Monthly (12/year) or Annual (1/year). |
| Signing date        |              | Optional. Gives the amortization table calendar dates. |

Then either **mode A, from purchase**: purchase price (required), initial savings (default 0, money contributed at the start) and initial expenses (default 0: taxes, notary, registry, agency, ...); or **mode B**: the loan amount (required).

Validation:

* Purchase price > 0 and the resulting loan amount > 0.
* 0 ≤ TIN ≤ 100; 1 ≤ duration ≤ 50 years.
* Initial savings ≥ 0, initial expenses ≥ 0, and (mode A) savings < price + expenses.

A saved mortgage shows a summary: loan amount, payment per period, mortgage percentage of the purchase price (`—` in mode B) and the amortization table.

### Calculations

`k` payments per year (12 or 1), `n = years · k` payments, `r = TIN / 100 / k` rate per period.

* **Down payment** (mode A) = initial savings − initial expenses (savings pay the expenses first).
* **Loan amount** `L` = price + expenses − savings (mode A), or the entered value (mode B).
* **Mortgage percentage of the purchase price** = `L / price` (mode A only).
* **Payment per period** `P = L · r / (1 − (1 + r)^−n)`; `P = L / n` if `r = 0`.
* **Amortization table**, for `i = 1..n` from balance `L`: interest = balance · r; principal = P − interest; balance −= principal; amortized capital += principal.
* **Signing date**: from the signing day to the end of its month, both included, only interest is paid, as an extra **period 0** row: interest = `L · TIN / 100 · days / 365` (Actual/365), principal 0. It counts in total interest and total paid, not in the number of payments, and takes no early amortization. Period `i` falls `i · 12 / k` months after the signing month.
* **Total interest** = sum of the interest column; **total amount paid** = L + total interest.

Money uses Python `Decimal` at full precision, rounded half-up to 2 decimals per period; the last payment is adjusted so the balance ends at exactly 0.00.

Reference example: L = 200,000 €, TIN 3%, 30 years, monthly → P ≈ 843.21 €.

### Early amortizations

From a saved mortgage's table the user registers at most one early amortization per period, applied right after that period's payment:

* **Capital**: an amount; same term, payment recalculated: `P' = payment(new balance, r, remaining periods)`.
* **Periods**: same payment, shorter term. Either a number of periods `N` to cut (months or years, by frequency), whose amount is `balance − P · (1 − (1 + r)^−(m − N)) / r` (`balance − P · (m − N)` if `r = 0`, `m` = remaining periods); or an amount, rounded down to the derived amount of the largest whole `N` it covers.

Rules:

* 0 < amount ≤ the balance after that period's payment; repaying it all cancels the loan.
* 1 ≤ `N` ≤ remaining periods; an amount must cover at least one period (the error gives the minimum).
* No amortization after the loan is paid off, including when earlier ones shortened the term.
* Editing the conditions (anything but the name; the signing date included) deletes the amortizations, after a confirmation.
* No early-repayment fee.

With amortizations, the summary also shows the current payment, total early amortized, interest saved and term shortened versus no amortizations; total interest and total paid include their effect.

### Mortgage views

**Single mortgage:** name and conditions (TIN, duration, frequency, signing date), loan amount, percentage of the purchase price (`—` in mode B), payment per period, total interest, total paid, last payment month (with a signing date) and the amortization table. From it the user switches mortgage, edits or deletes it.

Table columns: Year (monthly only), Period, Payment, Interest, Principal, Early amortization, Outstanding balance and Amortized capital. Monthly schedules show one year per page. An early amortization shows its amount and type: Capital, or Periods with the periods cut (e.g. "Periods · −12 months"). With a signing date, monthly schedules show Date (e.g. `Mar 2027`) instead of Year and one calendar year per page; annual ones show the calendar year.

**Comparison:** two or more saved mortgages, one column each, one row per value, in this order: name, duration, TIN, frequency, purchase price, initial savings, initial expenses, down payment, loan amount, percentage of the purchase price, payment per period. Purchase rows show `—` for mode B.

### Future

* Variable and mixed interest rates.
* Configuring a mortgage already being paid, to inspect its status.
* Desktop packaging (Linux and Windows installers).

## Investing module (MVP)

Keeps the user's stock market orders and values the portfolio in EUR with real market data: what each position is worth, how it moved today, what it cost, its gain and its weight.

### Restrictions

* Market data from Yahoo Finance via [`yfinance`](https://github.com/ranaroussi/yfinance): unofficial, possibly delayed (~15 min for stocks), for personal use. Fresh prices need internet access.
* Tradable: Yahoo quote types `EQUITY`, `ETF`, `MUTUALFUND` and `CRYPTOCURRENCY`. No bonds.
* Built from buy and sell market orders, typed in or imported from Trade Republic. No dividends or realized gains.
* Shown in EUR; other currencies converted with Yahoo's exchange rates.

### Market orders

| Field         | Default          | Notes |
|---------------|------------------|-------|
| Asset         |                  | Required. Buy: from a Yahoo search by name or ticker (results show name, ticker, exchange, type). Sell: from the assets held. |
| Date          | Today            | Required. Not in the future. |
| Price         | Latest price     | Required. ≥ 0 (0 for free units), per share, in the asset's major currency (`GBP` for `GBp`). |
| Shares        |                  | Required. > 0, up to 10 decimals. |
| Exchange rate | Rate of the date | Non-EUR assets: units of the currency per 1 EUR, pre-filled with Yahoo's close of that day (or the last before) and editable to match the broker. 1 for EUR. |
| Fee, Taxes    | 0                | Optional. ≥ 0, in EUR. |

Rules:

* An asset's first buy fetches its current price to confirm it has market data, and stores its name, exchange, type and currency.
* Orders apply by date, buys before sells on the same date. Creating, editing or deleting an order that leaves any sell short of shares is rejected, naming that sell.
* The orders page lists all orders newest first, filterable by asset. From it the user imports a broker's file, edits an order (all but asset and side) or deletes it after a confirmation.
* A sold-out asset leaves the main page but keeps its orders; an asset with no orders left is forgotten.

### Main page

Headline: total value, daily change (EUR and %), invested and unrealized gain (EUR and %).

One row per asset held, sorted by value (largest first) and sortable: asset (name, ticker, exchange; without market data it's marked and offers **Set symbol**), shares, price and average buy price (asset's currency), invested, value, daily change (EUR, %), unrealized gain (EUR, %) and weight.

The user places buys and sells (or sells from a row) and opens an asset's orders. A row or the asset's name opens its details page.

### Asset details page

Name, ticker, exchange, type, the row's figures, two charts and the asset's orders (editable and deletable). A sold-out asset keeps its orders and value history, without figures.

* **Investment value:** the daily **value** (EUR) of the shares held and the **invested** amount (a step at each order), over 1M, 6M, 1Y, YTD or Max (from the first order, default); weekly points over two years.
* **Scenarios:** month by month from today's value over 1, 5, 10 (default) or 20 years, with an optional monthly contribution (EUR): Pessimistic, Expected and Optimistic lines, a band between the outer two, and a dashed line of what was contributed (today's value plus contributions).

Both charts can be shown as a table. Without market data the value chart uses order prices and there are no scenarios; nor with less than a year of history. Price history is cached in memory for an hour, not stored; when Yahoo is unreachable the charts say so while figures and orders still show.

### Calculations

For an asset in currency `C`: `fx` = units of `C` per 1 EUR (Yahoo `EURC=X`; 1 for EUR), `fx_prev` its previous close, `rate` an order's own rate.

* Minor-unit prices (`GBp`, `ZAc`, `ILA`) are divided by 100 and treated as `GBP`, `ZAR`, `ILS`.
* **Position**, replaying orders by date at **weighted average cost**: a buy adds its shares, `shares · price` to the native cost and `shares · price / rate + fee + taxes` to the EUR cost; a sell removes its shares and the same fraction of both costs (its fee and taxes don't affect the position).
* **Average buy price** = native cost / shares (no fees). **Invested** = EUR cost (with fees).
* **Order value** = shares · price / rate. **Value** = shares · price / fx. **Previous value** = shares · previous close / fx_prev.
* **Daily change** = value − previous value (includes the day's FX move); % = change / previous value · 100.
* **Unrealized gain** = value − invested (includes FX since each buy); % = gain / invested · 100.
* **Portfolio:** total value = sum of values; daily change, gain and their % computed from the sums (gain only over assets with a value); total invested covers every asset held. **Weight** = value / total value · 100.

`Decimal` at full precision; money and percentages shown rounded half-up to 2 decimals.

**Value history:** per calendar day, shares held × the day's EUR close; missing closes or rates carry the last one. Today's point is the live value.

**Scenarios:** from the daily EUR closes of the last 10 years:

* `μ`, `σ`: annualized mean and standard deviation of log-returns, with closes per year measured from the data (~252 stocks, 365 crypto).
* Annual return `exp(μ) − 1`, capped to [−15%, +15%] (the page says when); `σ` as measured.
* 2,000 log-normal monthly paths with a fixed seed, adding the contribution at each month's end.
* Pessimistic, Expected, Optimistic = 10th, 50th, 90th percentiles per month.

Closes are split-adjusted, not dividend-adjusted, so orders entered before a split need the post-split shares.

### Market data freshness

* Prices and rates are cached in memory for 15 minutes.
* The last fetched price of each asset and rate is stored. When Yahoo is unreachable the page shows them, marked stale with their fetch time.
* An asset never priced shows `—`, is left out of the total and weights, and the page says the total is incomplete.
* **Assets without market data** are valued at their last order's price in EUR, without daily change. **Set symbol** gives them a listing; for another currency their orders are converted at each order's date, so their EUR cost is unchanged.

### Importing from Trade Republic

The user uploads the app's CSV "transaction export". It is read for the preview and the import, never stored; its personal-data columns (counterparty, IBAN, payment reference) are never read.

| Rows                                  | Imported as |
|---------------------------------------|-------------|
| Buys, sells, savings plans            | Orders with fee and taxes. Same product, side and price within 1 second = one order. |
| `FREE_RECEIPT`                        | A buy at the row's price, or 0. |
| `FREE_DELIVERY`                       | A sell at that day's close, or the last order's price (flagged as estimated). |
| Bonds, corporate actions, cancelled buys, unknown | Left out, with a warning. |
| `MIGRATION`, cash movements           | Left out; cash movements are counted. |

* **Listing** (once per product): crypto is `<code>-EUR`. Otherwise Yahoo by ISIN; without a EUR listing, by name; then [OpenFIGI](https://www.openfigi.com/api/documentation)'s German listings (only the ISIN is sent). Prefer EUR listings, German exchanges first, else the home listing; a listing already held is proposed. One whose close differs > 10% from the last trade's price is passed over or flagged.
* **Preview:** per product, the order count, the proposed listing (the user can pick another, search, or choose no market data) and import or skip; with hand-entered orders for the asset: keep both, replace them or skip.
* Imported orders keep the broker's booking ids, so re-importing adds nothing; deleting an order forgets its ids. The asset remembers its ISIN.
* All or nothing when Yahoo is unreachable. A product that can't be imported (e.g. sells more than it buys) is left out and reported; the rest are imported.
* EUR prices are converted to the listing's currency at each order date's rate.

## Future modules

Loans and savings: to be defined.

## Implementation

A **local web app** run on the user's machine (Linux and Windows):

```
Nuxt 4 SPA  ──REST/JSON──▶  FastAPI  ──▶  SQLite
 (web/)                      (api/)
```

* Layers (SOLID): `domain` (pure-Python maths and models, no framework, unit-tested in isolation), `market` (a `MarketDataProvider` interface over `yfinance`, so nothing else nor the tests touch the network), `persistence` (SQLModel repositories), `api` (routers and schemas).
* Only inputs are stored: mortgages with their amortizations, market orders with their assets and broker booking ids, and last known prices. Everything derived is computed on request.
* The database is `rubit.db` in the OS app-data directory (`platformdirs`), overridable with `RUBIT_DB_PATH`. New columns are added on startup (`persistence/db.py`); there is no migration tool yet.

### Repository layout

```
rubit-finance/
├── api/                  # FastAPI backend (pyproject.toml, openapi.json)
│   ├── src/rubit/
│   │   ├── domain/       # mortgage and portfolio maths
│   │   ├── market/       # provider interface, Yahoo Finance, OpenFIGI, caches
│   │   ├── persistence/  # SQLModel models + repositories
│   │   └── api/          # app, routers, schemas
│   └── tests/
├── web/                  # Nuxt frontend (app/: pages, components, composables, utils)
├── scripts/build.sh      # release bundle
└── .github/workflows/    # ci, release, promote
```

### API

Python 3.13, FastAPI, SQLModel (SQLite), `uv`.

| Method | Path | Description |
|--------|------|-------------|
| GET, POST | `/api/mortgages` | List with summaries; create. |
| GET, PUT, DELETE | `/api/mortgages/{id}` | Inputs, summary, totals and table; edit; delete. |
| GET | `/api/mortgages/compare?ids=1,2,…` | Comparison rows. |
| PUT, DELETE | `/api/mortgages/{id}/amortizations/{period}` | Create or replace; delete a period's early amortization. |
| GET | `/api/investments` | Portfolio totals and one row per asset held. |
| GET | `/api/investments/search?q=…` | Search Yahoo for buyable assets. |
| GET | `/api/investments/quote?symbol=…` | Currency and latest price. |
| GET | `/api/investments/fx?currency=…&date=…` | EUR rate of a currency on a date. |
| GET, POST | `/api/investments/orders[?symbol=…]` | Orders newest first, optionally of one asset; place an order. |
| PUT, DELETE | `/api/investments/orders/{id}` | Edit date, price, shares, rate, fee, taxes; delete. |
| POST | `/api/investments/import/preview` | What a Trade Republic export would import, with proposed listings. |
| POST | `/api/investments/import` | Import, with a listing and action per product. |
| PUT | `/api/investments/assets/{symbol}/symbol` | Set the listing of an asset without market data. |
| GET | `/api/investments/assets/{symbol}/history?range=…` | Daily value and invested amount. |
| GET | `/api/investments/assets/{symbol}/projection?years=…&monthly=…` | Scenarios. |

* Decimals are serialized as strings.
* `uv run rubit-openapi openapi.json` writes the OpenAPI schema; the web generates its TypeScript types from it (`pnpm gen:api`, `openapi-typescript`).

Checks (from `api/`): `ruff check .`, `ruff format --check .`, `pyright` (strict), `pytest -q` (with `pytest-cov`). The domain package has 100% coverage, including the reference example and `r = 0`.

### Webapp

Nuxt 4 SPA (`ssr: false`), TypeScript strict, Nuxt UI, `@nuxtjs/i18n` (English), `pnpm`. Amounts use `Intl.NumberFormat('en', { style: 'currency', currency: 'EUR' })`.

| Route | Description |
|-------|-------------|
| `/` | Saved mortgages. |
| `/mortgages/new`, `/mortgages/[id]/edit` | Configuration form (mode A or B). |
| `/mortgages/[id]` | Single mortgage view. |
| `/compare` | Select mortgages and compare. |
| `/investments` | Portfolio; buy and sell. |
| `/investments/orders` | Orders: filter by asset, edit, delete. |
| `/investments/import` | Trade Republic import: upload, preview, import. |
| `/investments/assets/[symbol]` | Asset details. |

Checks (from `web/`): `pnpm lint` (`@nuxt/eslint`), `pnpm typecheck` (`nuxi typecheck`), `pnpm test` (vitest + `@nuxt/test-utils`).

### Running

* **Development:** `uv run rubit --no-browser` in `api/` and `pnpm dev` in `web/`; Nuxt proxies `/api` to port 8000 (`nitro.devProxy`).
* **Production:** `uv run rubit` serves the API and the SPA on one port (`127.0.0.1:8000`) and opens the browser. The SPA comes from the package's `static/` folder, or `web/.output/public` (`pnpm generate`) in the repo.
* **Release bundle:** `scripts/build.sh` copies the generated SPA into the wheel and writes `dist/rubit-finance-<version>.zip` (wheel + `INSTALL.txt`), run with `uvx --from rubit_finance-<version>-py3-none-any.whl rubit`.

### CI/CD

GitHub Actions, following the release process in [CONTRIBUTING.md](CONTRIBUTING.md):

* `ci.yml` (pull requests and pushes to `main`): `api` runs the API checks, enforces the domain coverage and checks `openapi.json` is up to date; `web` checks the generated types are up to date and runs the web checks.
* `release.yml` (pushes to `main`): `python-semantic-release` opens the release PR from `release/next`; merging it tags the version and publishes a GitHub release (a prerelease for `-rc.N`) with the bundle attached.
* `promote.yml` (manual): opens the `release/promote` PR that turns the current release candidate into a stable release.

## Coding guidelines

* SOLID principles.
* Python: `ruff` and strict `pyright`. Web: `@nuxt/eslint` and strict TypeScript.
* Conventional Commits, GitHub Flow and the release process: see [CONTRIBUTING.md](CONTRIBUTING.md).
* Known issue: CONTRIBUTING.md mentions installers and a `website/` folder, which the MVP doesn't have (installers wait for desktop packaging).
