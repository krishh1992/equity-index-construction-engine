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
from tests.helpers import (
    InMemoryFundamentalsProvider,
    InMemoryPriceProvider,
    InMemoryUniverseProvider,
    make_business_days,
    make_fundamentals,
    make_market_data,
    make_universe,
)


class StrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.symbols = [f"S{i:02d}" for i in range(1, 13)]
        cls.business_days = make_business_days()
        cls.calendar = StaticCalendarProvider(cls.business_days)
        cls.universe = make_universe(cls.symbols)
        cls.fundamentals = make_fundamentals(cls.symbols)
        cls.market_data = make_market_data(cls.symbols, cls.business_days)
        cls.strategy = MQVLvIndexStrategy(
            config=MQVLvStrategyConfig(start_date=date(2008, 1, 1)),
            calendar_provider=cls.calendar,
            universe_provider=InMemoryUniverseProvider(cls.universe),
            price_provider=InMemoryPriceProvider(cls.market_data),
            fundamentals_provider=InMemoryFundamentalsProvider(cls.fundamentals),
        )
        cls.result = cls.strategy.run(end_date=date(2008, 3, 31))

    def test_selects_top_10_names(self) -> None:
        january_review = self.result.review_data[
            self.result.review_data["review_date"] == self.result.review_data["review_date"].min()
        ]
        selected = january_review[january_review["selected_flag"]].sort_values("selection_rank")
        self.assertEqual(len(selected), 10)
        self.assertListEqual(selected["symbol"].tolist(), [f"S{i:02d}" for i in range(1, 11)])

    def test_point_in_time_fundamentals_are_used(self) -> None:
        january_review = self.result.review_data[
            self.result.review_data["review_date"] == self.result.review_data["review_date"].min()
        ]
        s01 = january_review[january_review["symbol"] == "S01"].iloc[0]
        self.assertEqual(s01["roe"], 29)
        february_review = self.result.review_data[
            self.result.review_data["review_date"] > self.result.review_data["review_date"].min()
        ]
        feb_s01 = february_review[february_review["symbol"] == "S01"].iloc[0]
        self.assertEqual(feb_s01["roe"], 999)

    def test_score_weights_sum_to_one(self) -> None:
        january_review = self.result.review_data[
            self.result.review_data["review_date"] == self.result.review_data["review_date"].min()
        ]
        selected = january_review[january_review["selected_flag"]]
        self.assertAlmostEqual(float(selected["target_weight_equal"].sum()), 1.0)
        self.assertAlmostEqual(float(selected["target_weight_score"].sum()), 1.0)

    def test_roll_transitions_over_three_days(self) -> None:
        review_rows = pd.DataFrame(
            [
                {
                    "review_date": pd.Timestamp("2008-01-31"),
                    "effective_date": pd.Timestamp("2008-03-03"),
                    "symbol": "S01",
                    "selected_flag": True,
                    "selection_rank": 1,
                    "target_weight_equal": 1.0,
                    "target_weight_score": 1.0,
                },
                {
                    "review_date": pd.Timestamp("2008-02-29"),
                    "effective_date": pd.Timestamp("2008-03-06"),
                    "symbol": "S02",
                    "selected_flag": True,
                    "selection_rank": 1,
                    "target_weight_equal": 1.0,
                    "target_weight_score": 1.0,
                },
            ]
        )
        trading_days = pd.DatetimeIndex(["2008-03-03", "2008-03-04", "2008-03-05", "2008-03-06", "2008-03-07", "2008-03-10", "2008-03-11"])
        weights = self.strategy._build_weights_for_mode(review_rows, trading_days, self.strategy.config.weight_modes[0])
        pivot = weights.pivot(index="date", columns="symbol", values="weight").fillna(0.0)

        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-05"), "S01"], 1.0)
        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-06"), "S01"], 2 / 3, places=6)
        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-06"), "S02"], 1 / 3, places=6)
        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-07"), "S01"], 1 / 3, places=6)
        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-07"), "S02"], 2 / 3, places=6)
        self.assertAlmostEqual(pivot.loc[pd.Timestamp("2008-03-10"), "S02"], 1.0, places=6)


if __name__ == "__main__":
    unittest.main()
