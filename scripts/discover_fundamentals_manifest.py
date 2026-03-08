from __future__ import annotations

import argparse
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.ingestion.fundamentals import discover_fundamentals_manifest


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Auto-fill fundamentals ingest manifest using official NSE discovery endpoints.")
    parser.add_argument("--data-root", default=str(ROOT / "data"))
    parser.add_argument(
        "--manifest-csv",
        help="Defaults to data/metadata/fundamentals_ingest_manifest.csv.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest = Path(args.manifest_csv) if args.manifest_csv else Path(args.data_root) / "metadata" / "fundamentals_ingest_manifest.csv"
    output = discover_fundamentals_manifest(manifest_csv=manifest, data_root=args.data_root)
    print(f"Updated fundamentals manifest at {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
