from __future__ import annotations

import json
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.runner import main
from tests.helpers import make_business_days, make_fundamentals, make_market_data, make_universe


class RunnerTests(unittest.TestCase):
    def test_runner_writes_output_files(self) -> None:
        symbols = [f"S{i:02d}" for i in range(1, 13)]
        business_days = make_business_days()
        temp_path = ROOT / "tests" / "_tmp_runner"
        shutil.rmtree(temp_path, ignore_errors=True)
        temp_path.mkdir(parents=True, exist_ok=True)
        universe_csv = temp_path / "universe.csv"
        fundamentals_csv = temp_path / "fundamentals.csv"
        prices_csv = temp_path / "prices.csv"
        output_dir = temp_path / "output"

        try:
            make_universe(symbols).to_csv(universe_csv, index=False)
            make_fundamentals(symbols).to_csv(fundamentals_csv, index=False)
            make_market_data(symbols, business_days).to_csv(prices_csv, index=False)

            exit_code = main(
                [
                    "--mode",
                    "backtest",
                    "--universe-csv",
                    str(universe_csv),
                    "--fundamentals-csv",
                    str(fundamentals_csv),
                    "--prices-csv",
                    str(prices_csv),
                    "--start-date",
                    "2008-01-01",
                    "--end-date",
                    "2008-03-31",
                    "--output-dir",
                    str(output_dir),
                ]
            )

            self.assertEqual(exit_code, 0)
            self.assertTrue((output_dir / "review_data.csv").exists())
            self.assertTrue((output_dir / "constituent_weights.csv").exists())
            self.assertTrue((output_dir / "index_levels.csv").exists())
            metadata = json.loads((output_dir / "run_metadata.json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["mode"], "backtest")
        finally:
            shutil.rmtree(temp_path, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
