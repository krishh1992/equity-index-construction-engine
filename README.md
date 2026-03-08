# equity-index-construction-engine

Equity index construction engine for a custom Top-10 Nifty 500 MQVLv strategy.

## What is implemented

- Strategy configuration for a Top-10 Nifty 500 MQVLv index
- Provider interfaces for calendar, universe, prices, and fundamentals
- NSE-backed fetchers for trading holidays and bhavcopy price history
- MQVLv selection logic with monthly reviews, 3-day roll, and two weight modes
- Output tables for review selections, constituent weights, and daily index levels

## Package layout

- `src/equity_index_engine/config.py`
- `src/equity_index_engine/data_contracts.py`
- `src/equity_index_engine/providers/`
- `src/equity_index_engine/strategy/mqvlv.py`
- `tests/`

## Data expectations

The engine needs:

1. NSE trading days
2. point-in-time Nifty 500 membership snapshots
3. daily market data
4. point-in-time fundamentals snapshots

The NSE integrations cover the trading calendar and bhavcopy price history. Point-in-time universe membership and fundamentals are expected through CSV-backed providers or custom implementations.

## Running tests

```bash
python -m unittest discover -s tests -v
```

## Running the strategy

Backtest with local CSV inputs:

```bash
python scripts/run_mqvlv_index.py --mode backtest --universe-csv data/processed/universe.csv --fundamentals-csv data/processed/fundamentals.csv --prices-csv data/processed/price.csv --start-date 2018-01-01 --end-date 2026-03-08
```

Daily run with local PIT inputs and NSE price/calendar fetch:

```bash
python scripts/run_mqvlv_index.py --mode daily --universe-csv data/processed/universe.csv --fundamentals-csv data/processed/fundamentals.csv
```

If `data/processed/price.csv` exists, the runner uses it automatically. If it does not exist, the runner falls back to NSE bhavcopy archive fetches.

## Data layout

Initialize the local data folders:

```bash
python scripts/init_data_layout.py
```

This creates:

- `data/raw/prices`
- `data/raw/universe`
- `data/raw/fundamentals`
- `data/processed`
- `data/metadata`

Build the processed universe file from raw Nifty constituent files:

```bash
python scripts/build_universe_csv.py
```

Automate raw Nifty universe ingestion into `data/raw/universe`:

```bash
python scripts/ingest_universe_raw.py --start-month 2018-01-01 --end-month 2026-03-01
```

This downloads:

- the current official Nifty 500 constituent CSV
- monthly Nifty market-cap/weightage ZIP archives when available
- extracted archive contents into `data/raw/universe/extracted`

Build or refresh processed price history from NSE archives:

```bash
python scripts/build_price_csv.py --start-date 2018-01-01 --end-date 2026-03-08
```

Create fundamentals templates and build the processed fundamentals file:

```bash
python scripts/build_fundamentals_csv.py --template-only
python scripts/build_fundamentals_csv.py
```

`data/metadata/fundamentals_template.csv` defines the required schema. Raw fundamentals snapshots go into `data/raw/fundamentals`, one CSV per snapshot date or source extract.

Seed and use a fundamentals raw-ingest manifest:

```bash
python scripts/seed_fundamentals_manifest.py --start-date 2018-01-01 --end-date 2026-03-08
python scripts/discover_fundamentals_manifest.py
python scripts/ingest_fundamentals_raw.py
```

The manifest is written to `data/metadata/fundamentals_ingest_manifest.csv`. Fill it with official NSE or NSE archive URLs for financial-result or shareholding source files. The ingestor downloads those files into `data/raw/fundamentals/downloads` and extracts HTML/XBRL tables into `data/raw/fundamentals/extracted`.

To combine discovery and download in one step:

```bash
python scripts/ingest_fundamentals_raw.py --discover-missing
```

`seed_fundamentals_manifest.py` now creates one row per symbol, quarter, and document kind:

- `financial_results`
- `shareholding_pattern`
- `promoter_pledge`

`discover_fundamentals_manifest.py` then queries official NSE discovery endpoints and fills `url`, `source_type`, `announcement_date`, `source_title`, `api_source`, and `discovery_status` where a match is found.

## Windows batch entrypoints

Historical full-range build and backtest:

```bat
scripts\run_historical_pipeline.bat 2018-01-01 2026-03-08
```

Daily EOD refresh:

```bat
scripts\run_daily_eod_pipeline.bat
```

Or run daily refresh for a specific date:

```bat
scripts\run_daily_eod_pipeline.bat 2026-03-08 2025-03-08
```

## Notes

- The NSE integrations were implemented against public endpoints and archive URL patterns, but not executed here because the workspace has no network access.
- Live NSE HTTP requests are rate-limited with a default 3-second delay between requests. You can override this by setting `EQUITY_INDEX_HTTP_DELAY_SECONDS` before running the scripts.
- Adjusted prices can be supplied directly, or derived from raw prices with a corporate-actions table before running the strategy.
- The universe raw ingestor uses official Nifty public download patterns. Some historical months may not exist at the guessed archive URL; misses are recorded in `data/metadata/universe_ingest_metadata.json`.
- The fundamentals raw ingestor is manifest-driven because NSE does not provide a single public bulk PIT fundamentals feed. It automates the download and staging of official-source files, then the fundamentals builder normalizes usable tabular extracts into `data/processed/fundamentals.csv`.
- The new fundamentals manifest discovery is best-effort. It auto-fills filing URLs from official NSE endpoints, but some periods may still remain `not_found`, and raw downloaded filings are not guaranteed to be directly usable for factor extraction without additional normalization.
