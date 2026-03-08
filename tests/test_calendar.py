from __future__ import annotations

import unittest
from datetime import date
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.config import MQVLvStrategyConfig
from equity_index_engine.providers.csv import StaticCalendarProvider
from equity_index_engine.strategy.mqvlv import MQVLvIndexStrategy
from tests.helpers import InMemoryFundamentalsProvider, InMemoryPriceProvider, InMemoryUniverseProvider


class CalendarTests(unittest.TestCase):
    def test_fifth_business_day_schedule_uses_custom_calendar(self) -> None:
        business_days = pd.DatetimeIndex(
            [
                "2007-12-28",
                "2007-12-31",
                "2008-01-02",
                "2008-01-03",
                "2008-01-04",
                "2008-01-07",
                "2008-01-08",
                "2008-01-09",
                "2008-01-10",
            ]
        )
        calendar = StaticCalendarProvider(business_days=business_days)
        strategy = MQVLvIndexStrategy(
            config=MQVLvStrategyConfig(start_date=date(2008, 1, 1)),
            calendar_provider=calendar,
            universe_provider=InMemoryUniverseProvider(pd.DataFrame({"snapshot_date": [], "symbol": []})),
            price_provider=InMemoryPriceProvider(pd.DataFrame()),
            fundamentals_provider=InMemoryFundamentalsProvider(pd.DataFrame()),
        )

        schedule = strategy.build_review_schedule(
            all_business_days=business_days,
            first_live_day=pd.Timestamp("2008-01-02"),
            end_date=pd.Timestamp("2008-01-31"),
        )

        self.assertEqual(len(schedule), 1)
        self.assertEqual(schedule[0].review_date, pd.Timestamp("2007-12-31"))
        self.assertEqual(schedule[0].effective_date, pd.Timestamp("2008-01-08"))


if __name__ == "__main__":
    unittest.main()
