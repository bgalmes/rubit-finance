# Rubit Finance

Personal finance tools that run locally. See [PLAN.md](PLAN.md) for the full
scope. Modules:

- **Mortgages** (French amortization): enter a mortgage's conditions, see the
  full amortization schedule, plan early amortizations, and compare several
  loans side by side.
- **Investments**: record the buy and sell orders of the stocks, ETFs, funds and
  crypto you trade, and see what each position is worth in euros today, what it
  cost and its unrealized gain. Each asset has a page with how its value evolved
  and simulated scenarios of where it could go. Orders can be imported from Trade
  Republic's CSV transaction export. Prices come from Yahoo Finance (through `yfinance`), so this
  module needs internet access; when Yahoo can't be reached it shows the last known
  prices. An import may also ask OpenFIGI for a product's ticker, sending only its
  ISIN.

## Install

Requires [uv](https://docs.astral.sh/uv/). Download a release zip, unzip it,
and from that folder run:

```sh
uvx --from rubit_finance-<version>-py3-none-any.whl rubit
```

The app opens at <http://127.0.0.1:8000/>. Data is stored in your user data
folder (override with `RUBIT_DB_PATH`).

## Development

- `api/` — FastAPI backend (Python 3.13, uv)
- `web/` — Nuxt SPA (Node 22, pnpm)

Run the API and the web dev server in two terminals:

```sh
cd api && uv sync && uv run rubit --no-browser
cd web && pnpm install && pnpm dev
```

The Nuxt dev server proxies `/api` to the backend on port 8000.

### Tests and checks

```sh
cd api && uv run ruff check . && uv run pyright && uv run pytest
cd web && pnpm lint && pnpm typecheck && pnpm test
```

After changing the API, regenerate the schema and the web types:

```sh
cd api && uv run rubit-openapi openapi.json
cd web && pnpm gen:api
```

### Building the installer

```sh
scripts/build.sh
```

This bundles the SPA into the Python wheel and writes
`dist/rubit-finance-<version>.zip`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the branching model, commit
conventions and release process.
