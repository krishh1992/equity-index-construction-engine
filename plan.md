# Index Build Plan

## Goal

Rebuild the equity index construction engine from scratch in small, verifiable steps.

## Working Style

- Build one part at a time.
- Keep the code runnable at each stage.
- Add tests as each core behavior is introduced.
- Update this file after every meaningful change.

## Phases

### 1. Project Foundation

Status: `completed`

- Recreate the minimal Python project structure.
- Define package layout under `src/`.
- Add a basic test layout under `tests/`.
- Add project metadata and dependency configuration.

### 2. Core Domain Model

Status: `pending`

- Define index configuration objects.
- Define provider interfaces for calendar, universe, prices, and fundamentals.
- Define common data contracts and validation rules.

### 3. Data Layout And Local Storage

Status: `pending`

- Recreate the local data directory conventions.
- Add helpers for processed, raw, and metadata paths.
- Decide what should be cached locally and in what format.

### 4. Price Data Access

Status: `in_progress`

- Implement NSE price retrieval.
- Normalize NSE payloads into a stable internal schema.
- Add local caching and retry/session handling.
- Cover parsing behavior with tests.

### 5. Universe And Fundamentals Inputs

Status: `pending`

- Define the expected raw and processed inputs.
- Implement CSV-backed providers first.
- Add ingestion/normalization only after the contracts are stable.

### 6. Index Construction Logic

Status: `pending`

- Implement review schedule logic.
- Implement eligibility filters.
- Implement factor scoring and constituent selection.
- Implement weight generation and index level calculation.

### 7. Runner And Scripts

Status: `pending`

- Add a runnable CLI entrypoint.
- Add scripts for data preparation and index execution.
- Keep daily and backtest flows simple at first.

### 8. Validation And Hardening

Status: `pending`

- Add unit tests for each core module.
- Add a small end-to-end happy path test.
- Improve logging, metadata, and failure reporting.

## Current Focus

We are starting with `Phase 1. Project Foundation`.

## Progress Log

### 2026-03-10

- Reset the repository back to a minimal starting point while preserving `.git` history and the folder structure.
- Created this plan file to track the rebuild.
- Added standalone price data scripts for NSE JSON fetching and CSV rebuilding.
- Moved the NSE fetcher to `src/data_fetcher/nse_historical_eq.py`.
- Moved the CSV merge/parser to `src/data_paser/csv_parser_eq.py`.
- Split CSV handling into raw parsing in `src/data_paser/csv_parser_eq.py` and cleaning in `src/data_paser/csv_process.py`.
- Added a fixed-parameter runner under `scripts` and a first targeted test for the historical NSE fetcher.
- Switched the runner to a dynamic pass-through wrapper and updated the test to validate the January 2026 RELIANCE slice directly from `equity_test.json`.
- Added a CSV parser runner that merges new bhavcopy JSON files into per-symbol CSVs, archives processed JSON payloads, and stages symbol-specific CSV test fixtures.

## Next Step

Validate the NSE fetch flow with a live symbol and confirm the CSV schema we want to keep long term.
