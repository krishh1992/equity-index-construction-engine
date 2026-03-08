from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.pipelines.universe import build_universe_csv


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build processed universe.csv from raw Nifty constituent files.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument("--raw-dir", help="Defaults to data/raw/universe.")
    parser.add_argument("--output-csv", help="Defaults to data/processed/universe.csv.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output = build_universe_csv(raw_dir=args.raw_dir, output_csv=args.output_csv, data_root=args.data_root)
    print(f"Wrote universe history to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
