from __future__ import annotations

import json
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd


DATE_PATTERNS = [
    re.compile(r"(?P<year>20\d{2}|19\d{2})[-_](?P<month>\d{2})[-_](?P<day>\d{2})"),
    re.compile(r"(?P<year>20\d{2}|19\d{2})(?P<month>\d{2})(?P<day>\d{2})"),
    re.compile(r"(?P<day>\d{2})(?P<month>\d{2})(?P<year>20\d{2}|19\d{2})"),
]


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def infer_date_from_filename(path: str | Path) -> pd.Timestamp:
    path = Path(path)
    for pattern in DATE_PATTERNS:
        match = pattern.search(path.stem)
        if match:
            parts = {key: int(value) for key, value in match.groupdict().items()}
            return pd.Timestamp(year=parts["year"], month=parts["month"], day=parts["day"])
    raise ValueError(f"Could not infer a snapshot date from filename: {path.name}")


def normalize_symbol(symbol: object) -> str:
    if pd.isna(symbol):
        return ""
    return str(symbol).strip().upper()


def write_json(path: str | Path, payload: dict) -> None:
    Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def read_tabular_file(path: str | Path) -> pd.DataFrame:
    file_path = Path(path)
    if file_path.suffix.lower() == ".csv":
        return pd.read_csv(file_path)
    if file_path.suffix.lower() in {".xlsx", ".xls"}:
        try:
            return pd.read_excel(file_path)
        except ImportError as exc:  # pragma: no cover
            raise ImportError(
                f"Reading Excel files requires openpyxl. Convert {file_path.name} to CSV or install openpyxl."
            ) from exc
    raise ValueError(f"Unsupported raw file type: {file_path.suffix}")


def pick_column(frame: pd.DataFrame, candidates: list[str]) -> str | None:
    lower_to_original = {column.lower(): column for column in frame.columns}
    for candidate in candidates:
        if candidate.lower() in lower_to_original:
            return lower_to_original[candidate.lower()]
    return None
