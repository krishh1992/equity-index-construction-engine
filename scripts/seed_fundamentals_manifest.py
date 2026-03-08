from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.ingestion.fundamentals import seed_fundamentals_manifest
from equity_index_engine.pipelines.common import parse_iso_date


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Seed a fundamentals ingest manifest for official NSE filing URLs.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument("--universe-csv", help="Defaults to data/processed/universe.csv.")
    parser.add_argument("--start-date", default="2018-01-01")
    parser.add_argument("--end-date", help="Defaults to today.")
    parser.add_argument("--limit-symbols", type=int, help="Optional cap for seeding a smaller discovery manifest.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    end_date = parse_iso_date(args.end_date) if args.end_date else date.today()
    universe_csv = Path(args.universe_csv) if args.universe_csv else Path(args.data_root) / "processed" / "universe.csv"
    frame = pd.read_csv(universe_csv)
    symbols = sorted(frame["symbol"].astype(str).str.upper().unique().tolist())
    if args.limit_symbols:
        symbols = symbols[: args.limit_symbols]
    manifest = seed_fundamentals_manifest(
        symbols=symbols,
        start_date=parse_iso_date(args.start_date),
        end_date=end_date,
        data_root=args.data_root,
    )
    print(f"Wrote fundamentals manifest to {manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
