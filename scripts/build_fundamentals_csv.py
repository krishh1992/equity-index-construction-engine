from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.pipelines.fundamentals import (
    build_fundamentals_csv,
    write_fundamentals_template,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Create fundamentals templates and build processed fundamentals.csv.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument("--raw-dir", help="Defaults to data/raw/fundamentals.")
    parser.add_argument("--output-csv", help="Defaults to data/processed/fundamentals.csv.")
    parser.add_argument("--template-only", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    template, example = write_fundamentals_template(args.data_root)
    print(f"Wrote fundamentals template to {template}")
    print(f"Wrote fundamentals example to {example}")
    if args.template_only:
        return 0
    output = build_fundamentals_csv(raw_dir=args.raw_dir, output_csv=args.output_csv, data_root=args.data_root)
    print(f"Wrote fundamentals history to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
