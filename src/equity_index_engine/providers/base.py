from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

import pandas as pd


class CalendarProvider(ABC):
    @abstractmethod
    def get_business_days(self, start_date: date, end_date: date) -> pd.DatetimeIndex:
        raise NotImplementedError

    def nth_business_day(self, year: int, month: int, n: int) -> pd.Timestamp:
        month_start = pd.Timestamp(year=year, month=month, day=1)
        month_end = month_start + pd.offsets.MonthEnd(0)
        business_days = self.get_business_days(month_start.date(), month_end.date())
        if len(business_days) < n:
            raise ValueError(f"Month {year}-{month:02d} has fewer than {n} business days")
        return business_days[n - 1]

    def last_business_day_of_month(self, year: int, month: int) -> pd.Timestamp:
        month_start = pd.Timestamp(year=year, month=month, day=1)
        month_end = month_start + pd.offsets.MonthEnd(0)
        business_days = self.get_business_days(month_start.date(), month_end.date())
        if business_days.empty:
            raise ValueError(f"Month {year}-{month:02d} has no business days")
        return business_days[-1]


class UniverseProvider(ABC):
    @abstractmethod
    def get_universe(self, as_of: date) -> pd.DataFrame:
        raise NotImplementedError


class PriceProvider(ABC):
    @abstractmethod
    def get_market_data(
        self,
        symbols: list[str],
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        raise NotImplementedError


class FundamentalsProvider(ABC):
    @abstractmethod
    def get_fundamentals(self, as_of: date, symbols: list[str]) -> pd.DataFrame:
        raise NotImplementedError
