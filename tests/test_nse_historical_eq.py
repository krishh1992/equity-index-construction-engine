from __future__ import annotations

import json
import sys
import unittest
from datetime import date, datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data_fetcher.nse_historical_eq import build_request_url


class NseHistoricalEqTests(unittest.TestCase):
    def test_build_request_url_for_reliance_january_2026(self) -> None:
        request_url = build_request_url(
            symbol="RELIANCE",
            start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 15),
            series="EQ",
            data_type="priceVolume",
        )

        self.assertIn("symbol=RELIANCE", request_url)
        self.assertIn("from=01-01-2026", request_url)
        self.assertIn("to=15-01-2026", request_url)
        self.assertIn("type=priceVolume", request_url)
        self.assertIn("series=EQ", request_url)

    def test_equity_test_json_contains_january_2026_reliance_slice(self) -> None:
        fixture_path = ROOT / "data" / "raw" / "prices" / "test" / "RELIANCE_test.json"
        self.assertTrue(fixture_path.exists(), f"Missing fixture JSON: {fixture_path}")

        payload = json.loads(fixture_path.read_text(encoding="utf-8"))
        rows = payload.get("data", [])
        self.assertIsInstance(rows, list)

        january_slice = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            if row.get("CH_SYMBOL") != "RELIANCE":
                continue
            if row.get("CH_SERIES") != "EQ":
                continue
            display_date = row.get("mTIMESTAMP")
            if not display_date:
                continue
            trade_day = datetime.strptime(display_date, "%d-%b-%Y").date()
            if date(2026, 1, 1) <= trade_day <= date(2026, 1, 15):
                january_slice.append(row)

        self.assertTrue(january_slice, "Expected RELIANCE January 2026 rows in RELIANCE_test.json")
        self.assertEqual(
            [row["mTIMESTAMP"] for row in january_slice],
            [
                "14-Jan-2026",
                "13-Jan-2026",
                "12-Jan-2026",
                "09-Jan-2026",
                "08-Jan-2026",
                "07-Jan-2026",
                "06-Jan-2026",
                "05-Jan-2026",
                "02-Jan-2026",
                "01-Jan-2026",
            ],
        )


if __name__ == "__main__":
    unittest.main()
