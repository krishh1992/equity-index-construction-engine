from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.pipelines.common import parse_iso_date
from equity_index_engine.pipelines.prices import download_price_history


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Download or refresh processed price.csv from NSE archives.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument("--universe-csv", help="Universe CSV. Defaults to data/processed/universe.csv.")
    parser.add_argument("--start-date", default="2018-01-01")
    parser.add_argument("--end-date", help="Defaults to today.")
    parser.add_argument("--output-csv", help="Defaults to data/processed/price.csv.")
    parser.add_argument("--corporate-actions-csv")
    parser.add_argument("--replace", action="store_true", help="Overwrite output instead of appending.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    end_date = parse_iso_date(args.end_date) if args.end_date else date.today()
    output = download_price_history(
        universe_csv=args.universe_csv or (Path(args.data_root) / "processed" / "universe.csv"),
        start_date=parse_iso_date(args.start_date),
        end_date=end_date,
        data_root=args.data_root,
        output_csv=args.output_csv,
        append=not args.replace,
        corporate_actions_csv=args.corporate_actions_csv,
    )
    print(f"Wrote price history to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
