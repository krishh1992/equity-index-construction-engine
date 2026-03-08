from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from equity_index_engine.data_contracts import (
    validate_fundamentals,
    validate_market_data,
    validate_universe,
)
from equity_index_engine.providers.base import (
    CalendarProvider,
    FundamentalsProvider,
    PriceProvider,
    UniverseProvider,
)


@dataclass(slots=True)
class StaticCalendarProvider(CalendarProvider):
    business_days: pd.DatetimeIndex

    def __post_init__(self) -> None:
        self.business_days = pd.DatetimeIndex(pd.to_datetime(self.business_days)).normalize().sort_values()

    def get_business_days(self, start_date: date, end_date: date) -> pd.DatetimeIndex:
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date)
        mask = (self.business_days >= start) & (self.business_days <= end)
        return self.business_days[mask]


class CsvUniverseProvider(UniverseProvider):
    def __init__(self, csv_path: str | Path) -> None:
        self.csv_path = Path(csv_path)
        self._frame = validate_universe(pd.read_csv(self.csv_path))

    def get_universe(self, as_of: date) -> pd.DataFrame:
        timestamp = pd.Timestamp(as_of)
        eligible = self._frame[self._frame["snapshot_date"] <= timestamp]
        if eligible.empty:
            return self._frame.iloc[0:0].copy()
        latest_snapshot = eligible["snapshot_date"].max()
        result = eligible[eligible["snapshot_date"] == latest_snapshot].copy()
        result["as_of"] = timestamp
        return result


class CsvFundamentalsProvider(FundamentalsProvider):
    def __init__(self, csv_path: str | Path) -> None:
        self.csv_path = Path(csv_path)
        self._frame = validate_fundamentals(pd.read_csv(self.csv_path))

    def get_fundamentals(self, as_of: date, symbols: list[str]) -> pd.DataFrame:
        timestamp = pd.Timestamp(as_of)
        result = self._frame[
            (self._frame["symbol"].isin(symbols))
            & (self._frame["effective_date"] <= timestamp)
        ].copy()
        if result.empty:
            return result
        result = result.sort_values(["symbol", "effective_date"])
        result = result.groupby("symbol", as_index=False).tail(1)
        return result.reset_index(drop=True)


class CsvPriceProvider(PriceProvider):
    def __init__(self, csv_path: str | Path) -> None:
        self.csv_path = Path(csv_path)
        self._frame = validate_market_data(pd.read_csv(self.csv_path))

    def get_market_data(
        self,
        symbols: list[str],
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        start = pd.Timestamp(start_date)
        end = pd.Timestamp(end_date)
        result = self._frame[
            (self._frame["symbol"].isin(symbols))
            & (self._frame["date"] >= start)
            & (self._frame["date"] <= end)
        ].copy()
        return result.reset_index(drop=True)
