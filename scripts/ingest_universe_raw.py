from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.ingestion.universe import ingest_universe_raw_data
from equity_index_engine.pipelines.common import parse_iso_date


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download raw Nifty 500 universe files into data/raw/universe.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument("--start-month", default="2018-01-01", help="Use the first day of the month.")
    parser.add_argument("--end-month", help="Defaults to today.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    start_month = parse_iso_date(args.start_month)
    end_month = parse_iso_date(args.end_month) if args.end_month else date.today()
    result = ingest_universe_raw_data(start_month=start_month, end_month=end_month, data_root=args.data_root)
    print(f"Downloaded current constituent CSV to {result.constituent_csv}")
    print(f"Downloaded {len(result.downloaded_archives)} archive files")
    print(f"Extracted {len(result.extracted_files)} raw files")
    if result.failed_urls:
        print(f"Skipped {len(result.failed_urls)} archive URLs; see data/metadata/universe_ingest_metadata.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
