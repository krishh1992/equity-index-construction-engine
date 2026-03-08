from __future__ import annotations

import unittest
from datetime import date
import sys
from pathlib import Path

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


class BacktestTests(unittest.TestCase):
    def test_end_to_end_produces_levels_and_weights_for_both_modes(self) -> None:
        symbols = [f"S{i:02d}" for i in range(1, 13)]
        business_days = make_business_days()
        strategy = MQVLvIndexStrategy(
            config=MQVLvStrategyConfig(start_date=date(2008, 1, 1)),
            calendar_provider=StaticCalendarProvider(business_days),
            universe_provider=InMemoryUniverseProvider(make_universe(symbols)),
            price_provider=InMemoryPriceProvider(make_market_data(symbols, business_days)),
            fundamentals_provider=InMemoryFundamentalsProvider(make_fundamentals(symbols)),
        )

        result = strategy.run(end_date=date(2008, 3, 31))

        self.assertFalse(result.review_data.empty)
        self.assertFalse(result.constituent_weights.empty)
        self.assertFalse(result.index_levels.empty)
        self.assertSetEqual(set(result.index_levels["weight_mode"]), {"equal", "mqvlv_score"})
        first_levels = result.index_levels.groupby("weight_mode")["index_level"].first().to_dict()
        self.assertEqual(first_levels["equal"], 1000.0)
        self.assertEqual(first_levels["mqvlv_score"], 1000.0)


if __name__ == "__main__":
    unittest.main()
