from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


REQUIRED_MARKET_COLUMNS = {
    "date",
    "symbol",
    "close",
    "adj_close",
    "volume",
    "traded_value",
}

REQUIRED_FUNDAMENTAL_COLUMNS = {
    "symbol",
    "effective_date",
    "roe",
    "debt_to_equity",
    "eps_growth_variability_5y",
    "earnings_yield",
    "book_to_price",
    "sales_to_price",
    "dividend_yield",
    "promoter_pledge_pct",
}

REQUIRED_UNIVERSE_COLUMNS = {
    "snapshot_date",
    "symbol",
}


@dataclass(slots=True)
class StrategyRunResult:
    review_data: pd.DataFrame
    constituent_weights: pd.DataFrame
    index_levels: pd.DataFrame


def validate_market_data(frame: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_MARKET_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Market data is missing required columns: {sorted(missing)}")
    result = frame.copy()
    result["date"] = pd.to_datetime(result["date"]).dt.normalize()
    if "listing_date" in result.columns:
        result["listing_date"] = pd.to_datetime(result["listing_date"]).dt.normalize()
    return result


def validate_fundamentals(frame: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_FUNDAMENTAL_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Fundamentals data is missing required columns: {sorted(missing)}")
    result = frame.copy()
    result["effective_date"] = pd.to_datetime(result["effective_date"]).dt.normalize()
    return result


def validate_universe(frame: pd.DataFrame) -> pd.DataFrame:
    missing = REQUIRED_UNIVERSE_COLUMNS.difference(frame.columns)
    if missing:
        raise ValueError(f"Universe data is missing required columns: {sorted(missing)}")
    result = frame.copy()
    result["snapshot_date"] = pd.to_datetime(result["snapshot_date"]).dt.normalize()
    return result
