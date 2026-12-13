# Rubit Finance

Application to manage personal finances. It shows results to the user based on the data they enter. It will have several modules, each one with its own objective. The project starts with a module in charge of showing all the data derived from a mortgage, given its conditions.

This document defines the **MVP**: the Mortgage module plus the application stack, and the Investing module. Sections marked as future are out of scope.

## Rubit Finance Mortgage module (MVP)

This module computes all the data of a given mortgage. Given its conditions, it shows all the derived data to the user.

### Objective

Help the user compare different loans with real data, or help the user make decisions about a loan they are already paying.

It will help the user make decisions about future mortgage amortizations, cancellation, ...

### Restrictions or limitations

* Variable mortgages won't show all the real data of the mortgage, as the app can only make an estimation.
* The mortgage module won't have any integration with external APIs, so all its data will be computed with financial maths.
* It will only consider the French amortization system.
* Amounts are in EUR. The UI is in English only (i18n is set up so other languages can be added later).

### Details

The application lets you enter the data of different mortgages, save them, and then compare them in a table.

The next sections specify the input and the output of a mortgage.

#### Fixed interest rate mortgages configuration

To configure a mortgage you must enter the data that defines the mortgage conditions. You can either enter the purchase information (mode A) or the loan amount directly (mode B).

These fields are always shown, whichever mode you use:

| Field                  | Default value | Additional info                                  |
|------------------------|---------------|--------------------------------------------------|
| Descriptive name       | `Mortgage N`  | Optional. `N` is the next free number.           |
| Interest rate (TIN)    |               | Required. Nominal annual rate, in %.             |
| Duration (years)       |               | Required. Whole years.                           |
| Payment frequency      | Monthly       | Required. Monthly (12 payments/year) or Annual (1 payment/year). |
| Signing date           |               | Optional. Gives the amortization table calendar dates (see [Calculations](#calculations)). |

**Mode A: from purchase.** Fill in the next fields:

| Field                  | Default value | Additional info                                  |
|------------------------|---------------|--------------------------------------------------|
| Purchase price         |               | Required.                                        |
| Initial savings        | 0             | Money you contribute at the start.               |
| Initial expenses       | 0             | Taxes, notary, registry, agency, ...             |

**Mode B: loan amount.** Fill in only:

| Field                  | Default value | Additional info                                  |
|------------------------|---------------|--------------------------------------------------|
| Loan amount            |               | Required. The amount you need to borrow.         |

Validation rules:

* Purchase price > 0 and the resulting loan amount > 0.
* 0 ≤ TIN ≤ 100.
* 1 ≤ duration ≤ 50 years.
* Initial savings ≥ 0 and initial expenses ≥ 0.
* Mode A: initial savings < purchase price + initial expenses (otherwise there is nothing to borrow).

Once all the required fields are filled in and the mortgage is saved, you will see a summary of the configured mortgage with the next fields:

* Loan amount
* Payment per period
* Mortgage percentage of the purchase price (mode A only; `—` in mode B)
* Amortization table

> In the future you will be able to configure a mortgage which are you already paying. It will allow you to inspect the status of your mortgage.

#### Calculations

Notation:

* `k`: payments per year (12 for monthly, 1 for annual).
* `n = years · k`: total number of payments.
* `r = TIN / 100 / k`: interest rate per period.

Formulas:

* **Down payment** (mode A) = initial savings − initial expenses. The savings pay the expenses first, and the rest goes towards the price.
* **Loan amount** `L` = purchase price + initial expenses − initial savings (mode A), or the entered value (mode B).
* **Mortgage percentage of the purchase price** = `L / purchase price` (mode A only).
* **Payment per period** `P = L · r / (1 − (1 + r)^−n)`. If `r = 0`, then `P = L / n`.
* **Amortization table**, for each period `i = 1..n`, starting from balance = `L`:
  * interest = balance · r
  * principal = P − interest
  * balance = balance − principal
  * amortized capital = amortized capital + principal
* **Signing date** (optional): from the signing day to the end of its month, both included, only interest is paid. It is an extra **period 0** row before the regular payments: interest = `L · TIN / 100 · days / 365` (Actual/365), principal 0. Period `i` falls in the month `i · 12 / k` months after the signing month (monthly: period 1 is the month after signing; annual: the same month one year later). Period 0 counts in the total interest and total amount paid, not in the number of payments, and takes no early amortization.
* **Total interest** = sum of the interest column.
* **Total amount paid** = L + total interest.

Money handling: all calculations use Python `Decimal` at full precision. Results are rounded to 2 decimals (half-up) per period in the amortization table, and the last payment is adjusted so the outstanding balance ends at exactly 0.00.

Reference example: L = 200,000 €, TIN 3%, 30 years, monthly → P ≈ 843.21 €.

#### Early amortizations

From the amortization table of a saved mortgage you can register an early amortization on any period. It is applied right after that period's regular payment, and there is at most one per period. There are two types:

* **Capital**: you enter an amount. The term stays the same and the payment is recalculated over the remaining periods: `P' = periodic payment(new balance, r, remaining periods)`.
* **Periods**: the payment stays the same and the term gets shorter. You enter either:
  * an amount: it is rounded down to the amount that cuts the most whole periods it covers (the derived amount below for the largest such `N`), so a periods amortization always cuts whole periods, or
  * a number of periods `N` to cut (months for monthly payments, years for annual ones): the amount is derived as `balance − P · (1 − (1 + r)^−(m − N)) / r` (or `balance − P · (m − N)` if `r = 0`), where `m` is the number of remaining periods.

Rules:

* The amount must be > 0 and at most the outstanding balance after that period's payment. Repaying the whole balance cancels the loan.
* `N` must be ≥ 1 and at most the remaining periods. A periods amortization given as an amount must cover at least one period (the error gives the minimum amount).
* An amortization can't fall on a period after the loan is already paid off, including when earlier amortizations shortened the term.
* Editing the mortgage conditions (anything but the name, including the signing date) deletes its early amortizations, after a confirmation.
* There is no early-repayment fee.

With amortizations, the summary also shows the current payment per period, the total early amortized, the interest saved and how much the term was shortened, compared with the same mortgage without amortizations. Total interest and total amount paid include their effect.

#### Mortgage data

This is a separate view with the details of the saved mortgages. From this view you can switch the mortgage being viewed, edit or delete it, or compare several saved mortgages in a single table.

Single mortgage view:

* Descriptive name and conditions (TIN, duration, payment frequency, signing date if set).
* Loan amount.
* Mortgage percentage of the purchase price (`—` in mode B).
* Payment per period.
* Total interest paid.
* Total amount paid.
* Last payment month (only with a signing date).
* Amortization table.

The amortization table has the next columns: Year (monthly payments only), Period, Payment, Interest, Principal (amortization payment), Early amortization, Outstanding balance (living capital) and Amortized capital. Monthly schedules show one year per page. A row with an early amortization shows its applied amount and its type: Capital, or Periods with the periods it cut (e.g. "Periods · −12 months").

With a signing date, monthly schedules replace Year with Date (month and year, e.g. `Mar 2027`) and show one calendar year per page; annual schedules get a Year column with the calendar year.

Multiple mortgage view:

The user selects two or more saved mortgages. A single table is shown with one column per mortgage and one row for each of the next values:

* Descriptive name.
* Mortgage duration (years).
* Interest rate (TIN).
* Payment frequency.
* Purchase price.
* Initial savings.
* Total initial expenses.
* Down payment (initial savings minus initial expenses).
* Loan amount.
* Mortgage percentage of the purchase price.
* Payment per period.

For mortgages entered in mode B, the purchase-related rows (purchase price, initial savings, initial expenses, down payment and percentage of the purchase price) show `—`.

### Future implementation

* Variable interest rate mortgages.
* Mixed interest rate mortgages.
* Desktop packaging (Linux and Windows installers).

## Rubit Finance loans module

Future definition.

## Rubit Finance investing module

This module keeps the user's stock market orders and shows the current value, in euros, of the assets they hold.

### Objective

Give the user a single view of their investment portfolio valued with real market data: how much each position is worth today in EUR, how much it moved today, what it cost and how much it has gained, and how much of the portfolio it represents.

### Restrictions or limitations

* Market data comes from Yahoo Finance through the [`yfinance`](https://github.com/ranaroussi/yfinance) package. It is unofficial, it may be delayed (typically 15 minutes for stocks) and it is meant for personal use. The module needs internet access to show fresh prices.
* Only stocks, ETFs, mutual funds and crypto can be traded (Yahoo quote types `EQUITY`, `ETF`, `MUTUALFUND` and `CRYPTOCURRENCY`).
* The portfolio is built from buy and sell market orders, typed in or imported from Trade Republic. It doesn't track dividends or realized gains. Bonds aren't supported.
* Values are shown in EUR. Assets quoted in other currencies are converted with Yahoo's exchange rates.

### Details

#### Market orders

The user records the **buy** and **sell** orders they placed with their broker. What they hold of each asset is computed from these orders.

| Field         | Default value | Additional info                                              |
|---------------|---------------|--------------------------------------------------------------|
| Asset         |               | Required. Buy: picked from a Yahoo Finance search by name or ticker (each result shows its name, ticker, exchange and type). Sell: picked from the assets held. |
| Date          | Today         | Required. Can't be in the future.                            |
| Price         | Latest price  | Required. ≥ 0 (0 for units received for free), per share, in the asset's currency (the major unit: `GBP` for assets quoted in `GBp`). |
| Shares        |               | Required. > 0, fractional with up to 10 decimals.            |
| Exchange rate | Rate of the date | Required for non-EUR assets: units of the asset's currency per 1 EUR on the order date. Pre-filled with Yahoo's close of that day (or the last day before it) and editable, to match the broker's rate. 1 for EUR assets. |
| Fee           | 0             | Optional. ≥ 0, in EUR.                                       |
| Taxes         | 0             | Optional. ≥ 0, in EUR.                                       |

Rules:

* When an asset is bought for the first time, its current price is fetched to confirm it has market data; its name, exchange, type and currency are stored with it.
* Orders are applied by date; on the same date buys go before sells. A sell can't take more shares than are held at its date: creating, editing or deleting an order that would leave any sell short is rejected with a message naming that sell.
* The orders page lists every order, newest first, and can be filtered by asset. From it the user imports a broker's file, edits an order (date, price, shares, rate, fee and taxes; not its asset or side) or deletes it, after a confirmation.
* An asset that is sold out leaves the main page; its orders stay in the list. An asset whose orders are all deleted is forgotten.

#### Main page

Headline figures:

* Total portfolio value (EUR).
* Daily change of the portfolio, in EUR and %.
* Invested: what the shares held cost (EUR).
* Unrealized gain, in EUR and %.

A table with one row per asset held, sorted by value in EUR (largest first) and sortable:

* Asset: name, ticker and exchange. An asset without market data is marked, and offers **Set symbol**.
* Shares.
* Price per share, in the asset's own currency.
* Average buy price, in the asset's own currency.
* Invested (EUR).
* Value (EUR).
* Daily change, in EUR and %.
* Unrealized gain, in EUR and %.
* Weight: the asset's share of the total portfolio value, in %.

From the page the user places a buy or a sell, sells a held asset from its row, and opens the orders of an asset. Clicking a row, or the asset's name, opens its details page.

#### Asset details page

It shows the asset's name, ticker, exchange and type, the figures of its row, two charts and its orders, which can be edited and deleted. An asset that is sold out keeps its orders and value history, without figures.

**Investment value**: two lines, the **value** (EUR) of the shares held on each day and the **invested** amount (EUR cost, a step at each order). The period is 1M, 6M, 1Y, YTD or Max (from the first order, the default); over two years, one point per week.

**Scenarios**: how the value could evolve from today's, month by month, over 1, 5, 10 (default) or 20 years, with an optional monthly contribution (EUR). Three lines (Pessimistic, Expected, Optimistic), a band between the outer two and a dashed line of what was contributed (today's value plus the contributions).

Both charts also offer their figures as a table. An asset without market data has its value chart drawn from its order prices, and no scenarios. Nor are there scenarios with less than a year of price history. The price history isn't stored: it's cached in memory for an hour, and when Yahoo can't be reached the charts say so while the figures and orders still show.

#### Calculations

Notation: for an asset quoted in currency `C`, `fx` is the number of units of `C` per 1 EUR (Yahoo symbol `EURC=X`; `fx = 1` for EUR), and `fx_prev` its previous close. An order's own rate is `rate`.

* Prices quoted in minor units (`GBp`, `ZAc`, `ILA`) are divided by 100 and treated as the major currency (`GBP`, `ZAR`, `ILS`).
* **Position**, replaying the orders of an asset by date at the **weighted average cost**:
  * A buy adds its shares, `shares · price` to the native cost and `shares · price / rate + fee + taxes` to the EUR cost.
  * A sell takes away its shares and the same fraction of both costs, so the average price doesn't change. Its fee and taxes only reduce what the sale brought in, so they don't affect the position.
* **Average buy price** = native cost / shares (fees and taxes not included). **Invested** = EUR cost (included).
* **Order value (EUR)** = shares · price / rate (fees and taxes not included).
* **Value (EUR)** = shares · price / fx.
* **Previous value (EUR)** = shares · previous close / fx_prev.
* **Daily change (EUR)** = value − previous value. It includes the exchange-rate move of the day.
* **Daily change (%)** = daily change / previous value · 100.
* **Unrealized gain (EUR)** = value − invested; **(%)** = gain / invested · 100. It includes the exchange-rate move since each buy.
* **Total value** = sum of the values. The portfolio daily change and unrealized gain, and their %, are computed the same way from the sums (the gain only over assets that have a value). The total invested includes every asset held.
* **Weight** = value / total value · 100.

Money is computed with `Decimal` at full precision and rounded to 2 decimals (half-up) when shown; percentages are rounded to 2 decimals.

**Value history.** For each calendar day, the shares held that day × the day's close in EUR; a day without a close or exchange rate keeps the last one. Today's point is the live value, the same as the portfolio's.

**Scenarios.** From the daily EUR closes of the last 10 years (so exchange-rate moves count):

* `μ` and `σ` are the annualized mean and standard deviation of the log-returns. The closes per year are measured from the data (about 252 for stocks, 365 for crypto).
* The annual return used is `exp(μ) − 1`, capped to [−15%, +15%]; the page says when it was capped. `σ` is used as measured.
* 2,000 monthly paths are simulated (log-normal, fixed random seed, so the same inputs give the same result), adding the contribution at the end of each month.
* Pessimistic, Expected and Optimistic are the 10th, 50th and 90th percentiles of each month.

Closes are adjusted for splits, not for dividends. Orders entered before a split don't match them: the history, like the current value, needs the shares of after the split.

#### Market data freshness

* Prices and exchange rates are cached in memory for 15 minutes.
* The last price fetched for every asset and exchange rate is stored in the database. When Yahoo can't be reached, the page shows the last known values, marked as stale with the time they were fetched.
* An asset that has never had a price shows `—`, is left out of the total and the weights, and the page says the total is incomplete.

#### Importing from Trade Republic

The user uploads the CSV "transaction export" of the Trade Republic app. The file is read for the preview and again for the import, and never stored; the columns with personal data (counterparty, IBAN, payment reference) are never read.

| Rows of the file                 | Imported as |
|----------------------------------|-------------|
| Trades: buys, sells, savings plans | Orders, with their fee and taxes. Rows of the same product, side and price booked within 1 second are one order. |
| Units received (`FREE_RECEIPT`)  | A buy at the row's price, or 0. |
| Units sent out (`FREE_DELIVERY`) | A sell at that day's close, or the last order's price. The preview says the price is estimated. |
| Bonds, corporate actions, cancelled buys, unknown rows | Left out, with a warning. |
| Internal moves (`MIGRATION`), cash movements | Left out; cash movements are counted. |

* **Finding the listing** (once per product): a crypto is `<code>-EUR`. Otherwise a Yahoo search by ISIN; if it has no EUR listing, a search by name; then [OpenFIGI](https://www.openfigi.com/api/documentation)'s German listings (only the ISIN is sent). EUR listings are preferred, German exchanges first; without one, the home listing. A listing already held in Rubit is proposed. A listing whose close differs more than 10% from the price of the last trade is passed over, or flagged.
* **Preview:** per product, the number of orders, the proposed listing (the user can pick another, search, or choose no market data) and an action: import or skip; when the asset has orders entered by hand, keep both, replace them or skip.
* Each imported order keeps the broker's booking ids, so importing a file again adds nothing. Deleting an order forgets its ids.
* The asset remembers the ISIN, so later imports don't search again.
* An import is all or nothing when Yahoo can't be reached. A product that can't be imported (for example, the file sells more than it buys) is left out and reported; the others are imported.
* EUR prices are converted to the listing's currency with the rate of each order's date.

**Assets without market data** are valued at their last order's price, in EUR, without daily change. **Set symbol** gives them a listing; for one in another currency, their orders are converted at each order's date, so their cost in EUR doesn't change.

## Rubit Finance savings module

Future definition.

## Implementation

The MVP is a **local web app**: a Nuxt frontend and a FastAPI backend, run on the user's machine (Linux and Windows). Packaging it as a desktop app is listed under [Future implementation](#future-implementation).

### Architecture

```
Nuxt 4 SPA  ──REST/JSON──▶  FastAPI  ──▶  SQLite
 (web/)                      (api/)
```

* All finance maths lives in a pure-Python domain package in the API, with no framework dependencies, so it can be unit-tested in isolation.
* Market data (Yahoo Finance through `yfinance`) sits behind a `MarketDataProvider` interface in a `market` package, so the rest of the API, and the tests, never depend on the network.
* Layers are kept separate (SOLID): `domain` (calculations and models), `persistence` (repository over SQLite), `api` (HTTP routers and schemas).
* The mortgage inputs are what gets stored. Derived data (payment, amortization table, totals) is computed on request. Likewise, only the market orders (with their assets) and the last known market prices are stored; positions and valuations are computed on request. Imported orders also keep the broker's booking ids.
* The SQLite database file lives in the OS app-data directory (for example with `platformdirs`).

### Repository layout

Monorepo:

```
rubit-finance/
├── api/                  # FastAPI backend
│   ├── pyproject.toml
│   ├── src/rubit/
│   │   ├── domain/       # mortgage and portfolio maths, pure Python
│   │   ├── market/       # market data: provider interface, Yahoo Finance, price cache
│   │   ├── persistence/  # SQLModel models + repositories
│   │   └── api/          # FastAPI app, routers, schemas
│   └── tests/
├── web/                  # Nuxt frontend
│   ├── app/              # pages, components, composables
│   └── ...
└── .github/workflows/
```

### API

Stack: Python 3.13, FastAPI, SQLModel (SQLite), managed with `uv`.

Endpoints:

| Method | Path                               | Description                                               |
|--------|------------------------------------|-----------------------------------------------------------|
| GET    | `/api/mortgages`                   | List saved mortgages, with their summary.                 |
| POST   | `/api/mortgages`                   | Create a mortgage.                                        |
| GET    | `/api/mortgages/{id}`              | Get the inputs, summary, totals and amortization table.   |
| PUT    | `/api/mortgages/{id}`              | Edit a mortgage.                                          |
| DELETE | `/api/mortgages/{id}`              | Delete a mortgage.                                        |
| GET    | `/api/mortgages/compare?ids=1,2,…` | Comparison rows for the selected mortgages.               |
| PUT    | `/api/mortgages/{id}/amortizations/{period}` | Create or replace the early amortization of a period. |
| DELETE | `/api/mortgages/{id}/amortizations/{period}` | Delete the early amortization of a period.   |
| GET    | `/api/investments`                 | Portfolio valuation from the orders: totals and one row per asset held. |
| GET    | `/api/investments/search?q=…`      | Search Yahoo Finance for assets that can be bought.       |
| GET    | `/api/investments/quote?symbol=…`  | An asset's currency and latest price, to fill in an order. |
| GET    | `/api/investments/fx?currency=…&date=…` | The EUR exchange rate of a currency on a date.       |
| GET    | `/api/investments/orders?symbol=…` | Market orders, newest first; optionally of one asset.     |
| POST   | `/api/investments/orders`          | Place a buy or sell order.                                |
| PUT    | `/api/investments/orders/{id}`     | Edit an order's date, price, shares, rate, fee and taxes. |
| DELETE | `/api/investments/orders/{id}`     | Delete an order.                                          |
| POST   | `/api/investments/import/preview`  | What a Trade Republic export would import, with the proposed listings. |
| POST   | `/api/investments/import`          | Import it, with a listing and an action per product.      |
| PUT    | `/api/investments/assets/{symbol}/symbol` | Give an asset without market data its listing.     |
| GET    | `/api/investments/assets/{symbol}/history?range=…` | An asset's value and invested amount, day by day. |
| GET    | `/api/investments/assets/{symbol}/projection?years=…&monthly=…` | The scenarios of an asset held. |

* Decimal amounts are serialized as strings to avoid losing precision.
* The OpenAPI schema is used to generate the TypeScript types for the frontend (`openapi-typescript`).

Checks (run from `api/`):

```sh
ruff check .
ruff format --check .
pyright
pytest -q
```

Tooling: `ruff` (lint and format), `pyright` in strict mode, `pytest` with `pytest-cov`. The domain package should have full test coverage of the calculations, including the reference example and the `r = 0` case.

### Webapp

Stack: Nuxt 4 in SPA mode (`ssr: false`), TypeScript strict, Nuxt UI, `@nuxtjs/i18n` (English only), managed with `pnpm`.

Pages:

| Route                   | Description                                      |
|-------------------------|--------------------------------------------------|
| `/`                     | List of saved mortgages.                         |
| `/mortgages/new`        | Configuration form (mode A or mode B).           |
| `/mortgages/[id]`       | Single mortgage view.                            |
| `/mortgages/[id]/edit`  | Edit form.                                       |
| `/compare`              | Select mortgages and show the comparison table.  |
| `/investments`          | Portfolio: assets held, valued in EUR; buy and sell. |
| `/investments/orders`   | Market orders: list (filter by asset), edit and delete. |
| `/investments/assets/[symbol]` | Asset details: figures, value history, scenarios and orders. |

* Amounts are formatted with `Intl.NumberFormat('en', { style: 'currency', currency: 'EUR' })`.

Checks (run from `web/`):

```sh
pnpm lint        # @nuxt/eslint
pnpm typecheck   # nuxi typecheck
pnpm test        # vitest + @nuxt/test-utils
```

### Running locally

* **Development:** run `uv run fastapi dev` in `api/` and `pnpm dev` in `web/`. Nuxt proxies `/api` to FastAPI (`nitro.devProxy`).
* **Production:** `pnpm generate` builds the static SPA. FastAPI serves it from `web/.output/public` next to the API on a single port, and `uv run rubit` starts the server and opens the app on `localhost`.

### CI/CD

GitHub Actions:

* `ci.yml`, on every pull request and push to `main`:
  * `api` job: `uv sync`, then the API checks above.
  * `web` job: `pnpm install`, then the web checks above.
* `release.yml`, on `main`: follows the release process in [CONTRIBUTING.md](CONTRIBUTING.md) (`python-semantic-release`, `-rc.N` prereleases, manual promotion to stable). Until desktop packaging exists, releases attach a zipped build (API + static SPA) instead of installers.

## Coding guidelines

* SOLID principles.
* Python: `ruff` for lint and format, `pyright` in strict mode.
* Web: ESLint (`@nuxt/eslint`) and TypeScript strict.
* Conventional Commits, GitHub Flow and the release process are described in [CONTRIBUTING.md](CONTRIBUTING.md).

### Known inconsistencies in CONTRIBUTING.md

To be fixed separately:

* It links to `README.md#development`, but there is no `README.md`. The development instructions are in [Implementation](#implementation) in this file.
* It mentions installers and a `website/` folder, which the MVP doesn't have (installers are deferred to desktop packaging).
