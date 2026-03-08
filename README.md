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

## Notes

- The NSE integrations were implemented against public endpoints and archive URL patterns, but not executed here because the workspace has no network access.
- Adjusted prices can be supplied directly, or derived from raw prices with a corporate-actions table before running the strategy.
