from __future__ import annotations

import shutil
import sys
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.pipelines.fundamentals import build_fundamentals_csv, write_fundamentals_template
from equity_index_engine.pipelines.prices import download_price_history
from equity_index_engine.pipelines.universe import build_universe_csv
from equity_index_engine.providers.nse import NseBhavcopyPriceProvider
from tests.helpers import InMemoryPriceProvider, make_business_days, make_market_data, make_universe


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_root = ROOT / "tests" / "_tmp_pipeline"
        shutil.rmtree(self.temp_root, ignore_errors=True)
        self.temp_root.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_root, ignore_errors=True)

    def test_build_universe_csv_from_raw_files(self) -> None:
        raw_dir = self.temp_root / "raw" / "universe"
        raw_dir.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(
            {
                "Symbol": ["RELIANCE", "TCS"],
                "Company Name": ["Reliance Industries", "Tata Consultancy Services"],
                "ISIN Code": ["INE002A01018", "INE467B01029"],
            }
        ).to_csv(raw_dir / "nifty500_2024-12-31.csv", index=False)

        output = build_universe_csv(data_root=self.temp_root)
        built = pd.read_csv(output)

        self.assertListEqual(list(built.columns[:2]), ["snapshot_date", "symbol"])
        self.assertEqual(len(built), 2)
        self.assertEqual(sorted(built["symbol"].tolist()), ["RELIANCE", "TCS"])

    def test_build_fundamentals_csv_from_raw_snapshots(self) -> None:
        raw_dir = self.temp_root / "raw" / "fundamentals"
        raw_dir.mkdir(parents=True, exist_ok=True)
        write_fundamentals_template(self.temp_root)
        pd.DataFrame(
            {
                "symbol": ["RELIANCE", "TCS"],
                "effective_date": ["2024-12-31", "2024-12-31"],
                "roe": [0.14, 0.52],
                "debt_to_equity": [0.38, 0.02],
                "eps_growth_variability_5y": [0.27, 0.11],
                "earnings_yield": [0.061, 0.042],
                "book_to_price": [0.44, 0.25],
                "sales_to_price": [1.31, 0.88],
                "dividend_yield": [0.009, 0.013],
                "promoter_pledge_pct": [0.0, 0.0],
                "shares_outstanding": [6766000000, 3750000000],
                "free_float_shares": [3391000000, 1020000000],
            }
        ).to_csv(raw_dir / "fundamentals_2024-12-31.csv", index=False)

        output = build_fundamentals_csv(data_root=self.temp_root)
        built = pd.read_csv(output)

        self.assertEqual(len(built), 2)
        self.assertIn("promoter_pledge_pct", built.columns)
        self.assertTrue((self.temp_root / "processed" / "fundamentals_latest.csv").exists())

    def test_download_price_history_writes_processed_outputs(self) -> None:
        processed_dir = self.temp_root / "processed"
        raw_dir = self.temp_root / "raw" / "prices"
        processed_dir.mkdir(parents=True, exist_ok=True)
        raw_dir.mkdir(parents=True, exist_ok=True)

        symbols = ["S01", "S02"]
        universe_csv = processed_dir / "universe.csv"
        make_universe(symbols).to_csv(universe_csv, index=False)
        dates = make_business_days()
        market_data = make_market_data(symbols, dates)

        output = download_price_history(
            universe_csv=universe_csv,
            start_date=date(2008, 1, 1),
            end_date=date(2008, 1, 10),
            data_root=self.temp_root,
            price_provider=InMemoryPriceProvider(market_data),
        )
        built = pd.read_csv(output)
        self.assertFalse(built.empty)
        self.assertTrue((self.temp_root / "processed" / "business_days.csv").exists())

    def test_nse_price_provider_records_failed_days_and_continues(self) -> None:
        class FlakyBhavcopyProvider(NseBhavcopyPriceProvider):
            def _load_bhavcopy(self, trading_day: pd.Timestamp) -> pd.DataFrame:
                if trading_day == pd.Timestamp("2024-01-02"):
                    raise ConnectionResetError("Connection reset by peer")
                return pd.DataFrame(
                    [
                        {
                            "date": trading_day.normalize(),
                            "symbol": "RELIANCE",
                            "close": 100.0,
                            "adj_close": 100.0,
                            "volume": 1000,
                            "traded_value": 100000.0,
                            "listing_date": pd.NaT,
                            "is_fo_eligible": False,
                            "upper_circuit_hit": False,
                            "lower_circuit_hit": False,
                            "free_float_shares": pd.NA,
                        }
                    ]
                )

        provider = FlakyBhavcopyProvider(cache_dir=self.temp_root / "raw" / "prices" / "bhavcopy")
        result = provider.get_market_data(
            symbols=["RELIANCE"],
            start_date=date(2024, 1, 1),
            end_date=date(2024, 1, 3),
        )

        self.assertEqual(sorted(result["date"].dt.strftime("%Y-%m-%d").unique().tolist()), ["2024-01-01", "2024-01-03"])
        self.assertEqual(provider.failed_downloads, [{"date": "2024-01-02", "error": "Connection reset by peer"}])


if __name__ == "__main__":
    unittest.main()
