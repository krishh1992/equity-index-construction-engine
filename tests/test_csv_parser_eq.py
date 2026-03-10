from __future__ import annotations

import csv
import shutil
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data_paser.csv_parser_eq import rebuild_symbol_raw_csv_from_json_files
from data_paser.csv_process import process_raw_csv


class CsvParserEqTests(unittest.TestCase):
    def test_reliance_test_json_matches_reliance_test_csv(self) -> None:
        json_path = ROOT / "data" / "raw" / "prices" / "test" / "RELIANCE_test.json"
        expected_csv_path = ROOT / "data" / "metadata" / "prices" / "test" / "RELIANCE_test.csv"

        self.assertTrue(json_path.exists(), f"Missing JSON fixture: {json_path}")
        self.assertTrue(expected_csv_path.exists(), f"Missing CSV fixture: {expected_csv_path}")

        temp_root = ROOT / "tests" / "_tmp_csv_process"
        shutil.rmtree(temp_root, ignore_errors=True)
        temp_root.mkdir(parents=True, exist_ok=True)
        try:
            raw_output_dir = temp_root / "bhavcopy"
            raw_csv_path = rebuild_symbol_raw_csv_from_json_files(
                symbol="RELIANCE",
                json_files=[json_path],
                output_dir=raw_output_dir,
            )
            actual_csv_path = process_raw_csv(raw_csv_path=raw_csv_path, output_dir=raw_output_dir)

            with actual_csv_path.open("r", encoding="utf-8", newline="") as handle:
                actual_rows = list(csv.DictReader(handle))
            with expected_csv_path.open("r", encoding="utf-8", newline="") as handle:
                expected_rows = list(csv.DictReader(handle))

            self.assertEqual(expected_rows, actual_rows)
        finally:
            shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
