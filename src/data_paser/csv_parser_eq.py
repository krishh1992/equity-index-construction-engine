from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "prices" / "bhavcopy"
OUTPUT_DIR = ROOT / "data" / "metadata" / "prices" / "bhavcopy"

OUTPUT_COLUMNS = [
    "symbol",
    "series",
    "display_date",
    "trade_date",
    "previous_close",
    "open",
    "high",
    "low",
    "last",
    "close",
    "vwap",
    "volume",
    "traded_value",
    "total_trades",
    "deliverable_qty",
    "deliverable_pct",
]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build per-symbol raw CSV files from raw NSE JSON history files."
    )
    parser.add_argument(
        "--symbol",
        help="Optional symbol filter. If omitted, all symbols found in raw JSON files are rebuilt.",
    )
    parser.add_argument("--raw-dir", default=str(RAW_DIR))
    parser.add_argument("--output-dir", default=str(OUTPUT_DIR))
    return parser


def normalize_symbol(value: str) -> str:
    return value.strip().upper()


def parse_display_date(value: str) -> str:
    return datetime.strptime(value, "%d-%b-%Y").date().isoformat()


def parse_trade_timestamp(value: str) -> str:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()


def to_number(value):
    if value in (None, ""):
        return ""
    return value


def normalize_row(row: dict) -> dict[str, object]:
    display_date = row.get("mTIMESTAMP", "")
    trade_timestamp = row.get("CH_TIMESTAMP", "")
    parsed_display_date = parse_display_date(display_date) if display_date else ""
    parsed_trade_date = parse_trade_timestamp(trade_timestamp) if trade_timestamp else ""
    return {
        "symbol": normalize_symbol(str(row.get("CH_SYMBOL", ""))),
        "series": row.get("CH_SERIES", ""),
        "display_date": parsed_display_date,
        "trade_date": parsed_display_date or parsed_trade_date,
        "previous_close": to_number(row.get("CH_PREVIOUS_CLS_PRICE")),
        "open": to_number(row.get("CH_OPENING_PRICE")),
        "high": to_number(row.get("CH_TRADE_HIGH_PRICE")),
        "low": to_number(row.get("CH_TRADE_LOW_PRICE")),
        "last": to_number(row.get("CH_LAST_TRADED_PRICE")),
        "close": to_number(row.get("CH_CLOSING_PRICE")),
        "vwap": to_number(row.get("VWAP")),
        "volume": to_number(row.get("CH_TOT_TRADED_QTY")),
        "traded_value": to_number(row.get("CH_TOT_TRADED_VAL")),
        "total_trades": to_number(row.get("CH_TOTAL_TRADES")),
        "deliverable_qty": to_number(row.get("COP_DELIV_QTY")),
        "deliverable_pct": to_number(row.get("COP_DELIV_PERC")),
    }


def load_json_rows(json_path: Path) -> list[dict[str, object]]:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    rows = payload.get("data", [])
    if not isinstance(rows, list):
        raise ValueError(f"{json_path.name} does not contain a top-level 'data' list")
    normalized: list[dict[str, object]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        normalized.append(normalize_row(row))
    return normalized


def iter_symbol_json_files(raw_dir: Path, symbol: str | None = None) -> Iterable[Path]:
    pattern = "*.json" if symbol is None else f"{normalize_symbol(symbol)}_*.json"
    return sorted(raw_dir.glob(pattern))


def group_rows_by_symbol(raw_dir: Path, symbol: str | None = None) -> dict[str, list[dict[str, object]]]:
    grouped: dict[str, list[dict[str, object]]] = {}
    for json_path in iter_symbol_json_files(raw_dir, symbol):
        for row in load_json_rows(json_path):
            row_symbol = str(row["symbol"])
            grouped.setdefault(row_symbol, []).append(row)
    return grouped


def sort_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    return sorted(
        rows,
        key=lambda row: (
            str(row.get("symbol", "")),
            str(row.get("display_date") or row.get("trade_date") or ""),
        ),
    )


def write_csv_rows(output_path: Path, rows: list[dict[str, object]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in OUTPUT_COLUMNS})


def load_existing_csv_rows(csv_path: Path) -> list[dict[str, object]]:
    if not csv_path.exists():
        return []
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [
            {column: row.get(column, "") for column in OUTPUT_COLUMNS}
            for row in reader
        ]


def load_rows_for_symbol_from_json_files(symbol: str, json_files: list[Path]) -> list[dict[str, object]]:
    normalized_symbol = normalize_symbol(symbol)
    rows: list[dict[str, object]] = []
    for json_path in json_files:
        for row in load_json_rows(json_path):
            if str(row["symbol"]) == normalized_symbol:
                rows.append(row)
    return rows


def rebuild_symbol_raw_csv_from_json_files(
    symbol: str,
    json_files: list[Path],
    output_dir: Path,
) -> Path:
    normalized_symbol = normalize_symbol(symbol)
    source_rows = load_rows_for_symbol_from_json_files(normalized_symbol, json_files)
    raw_rows = sort_rows(source_rows)
    raw_output_path = output_dir / f"{normalized_symbol}_raw.csv"
    write_csv_rows(raw_output_path, raw_rows)
    return raw_output_path


def rebuild_all_symbol_raw_csvs(raw_dir: Path, output_dir: Path, symbol: str | None = None) -> list[Path]:
    grouped = group_rows_by_symbol(raw_dir, symbol)
    outputs: list[Path] = []
    for row_symbol, rows in sorted(grouped.items()):
        output_path = output_dir / f"{row_symbol}_raw.csv"
        write_csv_rows(output_path, sort_rows(rows))
        outputs.append(output_path)
    return outputs


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    raw_dir = Path(args.raw_dir)
    output_dir = Path(args.output_dir)
    if not raw_dir.exists():
        raise FileNotFoundError(f"Raw JSON directory does not exist: {raw_dir}")

    outputs = rebuild_all_symbol_raw_csvs(raw_dir=raw_dir, output_dir=output_dir, symbol=args.symbol)
    if not outputs:
        print(f"No JSON files found in {raw_dir}")
        return 0
    for output in outputs:
        print(f"Wrote {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
