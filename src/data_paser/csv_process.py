from __future__ import annotations

import argparse
import csv
from pathlib import Path

from data_paser.csv_parser_eq import OUTPUT_COLUMNS, normalize_symbol


ROOT = Path(__file__).resolve().parents[2]
INPUT_DIR = ROOT / "data" / "metadata" / "prices" / "bhavcopy"
OUTPUT_DIR = ROOT / "data" / "metadata" / "prices" / "bhavcopy"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Clean per-symbol raw CSV files into final per-symbol CSV files."
    )
    parser.add_argument("--symbol", help="Optional symbol filter. If omitted, all *_raw.csv files are processed.")
    parser.add_argument("--input-dir", default=str(INPUT_DIR))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    return parser


def load_csv_rows(csv_path: Path) -> list[dict[str, object]]:
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [{column: row.get(column, "") for column in OUTPUT_COLUMNS} for row in reader]


def remove_duplicates(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    by_key: dict[tuple[str, str], dict[str, object]] = {}
    for row in rows:
        key = (
            str(row.get("symbol", "")),
            str(row.get("display_date") or row.get("trade_date") or ""),
        )
        by_key[key] = row
    return sorted(
        by_key.values(),
        key=lambda row: (
            str(row.get("symbol", "")),
            str(row.get("display_date") or row.get("trade_date") or ""),
        ),
    )


def fill_blank_values(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    cleaned: list[dict[str, object]] = []
    for row in rows:
        cleaned.append(
            {
                column: ("nan" if row.get(column, "") in ("", None) else row.get(column, "nan"))
                for column in OUTPUT_COLUMNS
            }
        )
    return cleaned


def write_csv_rows(csv_path: Path, rows: list[dict[str, object]]) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "nan") for column in OUTPUT_COLUMNS})


def process_raw_csv(raw_csv_path: Path, output_dir: Path) -> Path:
    symbol = normalize_symbol(raw_csv_path.stem.removesuffix("_raw"))
    rows = load_csv_rows(raw_csv_path)
    cleaned_rows = fill_blank_values(remove_duplicates(rows))
    output_path = output_dir / f"{symbol}.csv"
    write_csv_rows(output_path, cleaned_rows)
    return output_path


def iter_raw_csv_files(input_dir: Path, symbol: str | None = None) -> list[Path]:
    if symbol:
        candidate = input_dir / f"{normalize_symbol(symbol)}_raw.csv"
        return [candidate] if candidate.exists() else []
    return sorted(input_dir.glob("*_raw.csv"))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    raw_csv_files = iter_raw_csv_files(input_dir=input_dir, symbol=args.symbol)
    if not raw_csv_files:
        print(f"No raw CSV files found in {input_dir}")
        return 0
    for raw_csv_path in raw_csv_files:
        output_path = process_raw_csv(raw_csv_path=raw_csv_path, output_dir=output_dir)
        print(f"Wrote {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
