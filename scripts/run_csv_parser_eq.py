from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from data_paser.csv_parser_eq import normalize_symbol, rebuild_symbol_raw_csv_from_json_files
from data_paser.csv_process import process_raw_csv


RAW_DIR = ROOT / "data" / "raw" / "prices" / "bhavcopy"
ARCHIVE_DIR = RAW_DIR / "archieve"
OUTPUT_DIR = ROOT / "data" / "metadata" / "prices" / "bhavcopy"
TEST_RAW_DIR = ROOT / "data" / "raw" / "prices" / "test"
TEST_OUTPUT_DIR = ROOT / "data" / "metadata" / "prices" / "test"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Parse new bhavcopy JSON files into per-symbol CSVs and archive the processed JSON files."
    )
    parser.add_argument("--symbol", help="Optional symbol filter. If omitted, all symbols in the current bhavcopy folder are processed.")
    parser.add_argument("--raw-dir", default=str(RAW_DIR))
    parser.add_argument("--archive-dir", default=str(ARCHIVE_DIR))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    parser.add_argument("--test-raw-dir", default=str(TEST_RAW_DIR))
    parser.add_argument("--test-output-dir", default=str(TEST_OUTPUT_DIR))
    return parser


def parse_symbol_from_filename(json_path: Path) -> str | None:
    stem_parts = json_path.stem.split("_")
    if not stem_parts:
        return None
    return normalize_symbol(stem_parts[0])


def collect_pending_json_files(raw_dir: Path, symbol: str | None = None) -> dict[str, list[Path]]:
    grouped: dict[str, list[Path]] = {}
    for json_path in sorted(raw_dir.glob("*.json")):
        file_symbol = parse_symbol_from_filename(json_path)
        if not file_symbol:
            continue
        if symbol and file_symbol != normalize_symbol(symbol):
            continue
        grouped.setdefault(file_symbol, []).append(json_path)
    return grouped


def collect_all_source_json_files(raw_dir: Path, archive_dir: Path, symbol: str | None = None) -> dict[str, list[Path]]:
    grouped = collect_pending_json_files(raw_dir=raw_dir, symbol=symbol)
    for json_path in sorted(archive_dir.glob("*.json")):
        file_symbol = parse_symbol_from_filename(json_path)
        if not file_symbol:
            continue
        if symbol and file_symbol != normalize_symbol(symbol):
            continue
        grouped.setdefault(file_symbol, []).append(json_path)
    return grouped


def archive_json_files(json_files: list[Path], archive_dir: Path) -> list[Path]:
    archive_dir.mkdir(parents=True, exist_ok=True)
    archived: list[Path] = []
    for json_path in json_files:
        target = archive_dir / json_path.name
        if target.exists():
            target.unlink()
        shutil.move(str(json_path), str(target))
        archived.append(target)
    return archived


def stage_test_csv(symbol: str, csv_path: Path, test_output_dir: Path) -> Path:
    test_output_dir.mkdir(parents=True, exist_ok=True)
    target = test_output_dir / f"{normalize_symbol(symbol)}_test.csv"
    shutil.copy2(csv_path, target)
    return target


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    raw_dir = Path(args.raw_dir)
    archive_dir = Path(args.archive_dir)
    output_dir = Path(args.output_dir)
    test_output_dir = Path(args.test_output_dir)
    pending = collect_pending_json_files(raw_dir=raw_dir, symbol=args.symbol)
    all_sources = collect_all_source_json_files(raw_dir=raw_dir, archive_dir=archive_dir, symbol=args.symbol)
    if not all_sources:
        print(f"No JSON files found in {raw_dir} or {archive_dir}")
        return 0

    for symbol, source_json_files in sorted(all_sources.items()):
        json_files = pending.get(symbol, [])
        raw_csv_path = rebuild_symbol_raw_csv_from_json_files(
            symbol=symbol,
            json_files=source_json_files,
            output_dir=output_dir,
        )
        csv_path = process_raw_csv(raw_csv_path=raw_csv_path, output_dir=output_dir)
        archived = archive_json_files(json_files=json_files, archive_dir=archive_dir) if json_files else []
        test_csv_path = stage_test_csv(symbol=symbol, csv_path=csv_path, test_output_dir=test_output_dir)
        print(f"Updated {csv_path}")
        print(f"Updated {raw_csv_path}")
        for archived_path in archived:
            print(f"Archived {archived_path}")
        print(f"Staged {test_csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
