from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.providers.base import FundamentalsProvider, PriceProvider, UniverseProvider


@dataclass(slots=True)
class InMemoryUniverseProvider(UniverseProvider):
    frame: pd.DataFrame

    def get_universe(self, as_of: date) -> pd.DataFrame:
        timestamp = pd.Timestamp(as_of)
        eligible = self.frame[self.frame["snapshot_date"] <= timestamp]
        if eligible.empty:
            return self.frame.iloc[0:0].copy()
        latest_snapshot = eligible["snapshot_date"].max()
        return eligible[eligible["snapshot_date"] == latest_snapshot].copy()


@dataclass(slots=True)
class InMemoryPriceProvider(PriceProvider):
    frame: pd.DataFrame

    def get_market_data(self, symbols: list[str], start_date: date, end_date: date) -> pd.DataFrame:
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date)
        return self.frame[
            (self.frame["symbol"].isin(symbols))
            & (self.frame["date"] >= start)
            & (self.frame["date"] <= end)
        ].copy()


@dataclass(slots=True)
class InMemoryFundamentalsProvider(FundamentalsProvider):
    frame: pd.DataFrame

    def get_fundamentals(self, as_of: date, symbols: list[str]) -> pd.DataFrame:
        timestamp = pd.Timestamp(as_of)
        result = self.frame[
            (self.frame["symbol"].isin(symbols))
            & (self.frame["effective_date"] <= timestamp)
        ].copy()
        if result.empty:
            return result
        return result.sort_values(["symbol", "effective_date"]).groupby("symbol", as_index=False).tail(1)


def make_business_days() -> pd.DatetimeIndex:
    return pd.bdate_range("2007-01-01", "2008-03-31")


def make_universe(symbols: list[str]) -> pd.DataFrame:
    rows = [{"snapshot_date": pd.Timestamp("2007-01-01"), "symbol": symbol} for symbol in symbols]
    return pd.DataFrame(rows)


def make_fundamentals(symbols: list[str]) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for idx, symbol in enumerate(symbols, start=1):
        base = 100 - idx
        rows.append(
            {
                "symbol": symbol,
                "effective_date": pd.Timestamp("2007-12-31"),
                "roe": 30 - idx,
                "debt_to_equity": 0.1 * idx,
                "eps_growth_variability_5y": 0.05 * idx,
                "earnings_yield": 0.12 - (idx * 0.002),
                "book_to_price": 0.8 - (idx * 0.01),
                "sales_to_price": 1.5 - (idx * 0.02),
                "dividend_yield": 0.03 - (idx * 0.0005),
                "promoter_pledge_pct": 0.05 if idx <= 10 else 0.25,
                "shares_outstanding": 1_000_000 + (idx * 10_000),
                "free_float_shares": 600_000 + (idx * 5_000),
                "marker": base,
            }
        )
        rows.append(
            {
                "symbol": symbol,
                "effective_date": pd.Timestamp("2008-01-31"),
                "roe": (999 if symbol == "S01" else 28 - idx),
                "debt_to_equity": 0.1 * idx,
                "eps_growth_variability_5y": 0.05 * idx,
                "earnings_yield": 0.12 - (idx * 0.002),
                "book_to_price": 0.8 - (idx * 0.01),
                "sales_to_price": 1.5 - (idx * 0.02),
                "dividend_yield": 0.03 - (idx * 0.0005),
                "promoter_pledge_pct": 0.05 if idx <= 10 else 0.25,
                "shares_outstanding": 1_000_000 + (idx * 10_000),
                "free_float_shares": 600_000 + (idx * 5_000),
                "marker": 999 if symbol == "S01" else base,
            }
        )
    return pd.DataFrame(rows)


def make_market_data(symbols: list[str], dates: pd.DatetimeIndex) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for idx, symbol in enumerate(symbols, start=1):
        price = 100.0 + idx
        free_float = 600_000 + (idx * 5_000)
        for day_number, day in enumerate(dates):
            drift = 0.0012 * (13 - idx)
            oscillation = ((-1) ** day_number) * (0.00005 * idx)
            daily_return = drift + oscillation
            if day_number > 0:
                price *= 1.0 + daily_return
            rows.append(
                {
                    "date": day,
                    "symbol": symbol,
                    "close": price,
                    "adj_close": price,
                    "volume": 50_000 * (13 - idx),
                    "traded_value": (50_000 * (13 - idx)) * price,
                    "free_float_shares": free_float,
                    "listing_date": pd.Timestamp("2006-12-31"),
                    "is_fo_eligible": idx <= 10,
                    "upper_circuit_hit": symbol == "S12" and day_number < 40,
                    "lower_circuit_hit": False,
                }
            )
    return pd.DataFrame(rows)
