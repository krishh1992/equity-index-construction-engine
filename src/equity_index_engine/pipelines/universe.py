from __future__ import annotations

from pathlib import Path

import pandas as pd

from equity_index_engine.data_layout import DataLayout
from equity_index_engine.pipelines.common import (
    infer_date_from_filename,
    normalize_symbol,
    pick_column,
    read_tabular_file,
    write_json,
)


def build_universe_csv(
    raw_dir: str | Path | None = None,
    output_csv: str | Path | None = None,
    data_root: str | Path = "data",
) -> Path:
    layout = DataLayout.from_root(data_root)
    layout.ensure()
    source_dir = Path(raw_dir) if raw_dir else layout.raw_universe
    files = sorted(
        [
            path
            for path in source_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in {".csv", ".xlsx", ".xls"}
        ]
    )
    if not files:
        raise ValueError(f"No raw universe files found in {source_dir}")

    frames: list[pd.DataFrame] = []
    skipped_files: dict[str, str] = {}
    for path in files:
        try:
            frames.append(_normalize_universe_file(path))
        except Exception as exc:
            skipped_files[str(path)] = str(exc)
    if not frames:
        raise ValueError(f"No usable universe files found in {source_dir}")
    universe = pd.concat(frames, ignore_index=True)
    universe = universe[universe["symbol"] != ""].copy()
    universe = (
        universe.sort_values(["snapshot_date", "symbol", "source_file"])
        .drop_duplicates(subset=["snapshot_date", "symbol"], keep="last")
        .reset_index(drop=True)
    )

    output_path = Path(output_csv) if output_csv else layout.processed_universe
    universe.to_csv(output_path, index=False)
    write_json(
        layout.metadata / "universe_build_metadata.json",
        {
            "source_dir": str(source_dir),
            "files": [str(path) for path in files],
            "skipped_files": skipped_files,
            "rows": int(len(universe)),
            "output_csv": str(output_path),
        },
    )
    return output_path


def _normalize_universe_file(path: Path) -> pd.DataFrame:
    frame = read_tabular_file(path)
    symbol_column = pick_column(frame, ["symbol", "ticker", "company symbol", "security symbol", "nse symbol"])
    if symbol_column is None:
        raise ValueError(f"Could not find a symbol column in {path.name}")

    snapshot_column = pick_column(frame, ["snapshot_date", "date", "as_of_date", "effective_date"])
    if snapshot_column:
        snapshot_dates = pd.to_datetime(frame[snapshot_column]).dt.normalize()
    else:
        snapshot_dates = pd.Series(infer_date_from_filename(path), index=frame.index)

    company_name_column = pick_column(frame, ["company_name", "company name", "security name"])
    isin_column = pick_column(frame, ["isin", "isin code"])

    result = pd.DataFrame(
        {
            "snapshot_date": snapshot_dates,
            "symbol": frame[symbol_column].map(normalize_symbol),
            "source_file": path.name,
        }
    )
    if company_name_column:
        result["company_name"] = frame[company_name_column].astype(str).str.strip()
    if isin_column:
        result["isin"] = frame[isin_column].astype(str).str.strip()
    return result
