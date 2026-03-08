from __future__ import annotations

from pathlib import Path

import pandas as pd

from equity_index_engine.data_contracts import validate_fundamentals
from equity_index_engine.data_layout import DataLayout
from equity_index_engine.pipelines.common import (
    infer_date_from_filename,
    normalize_symbol,
    pick_column,
    read_tabular_file,
    write_json,
)


FUNDAMENTAL_COLUMN_ALIASES = {
    "symbol": ["symbol", "ticker", "security symbol", "nse symbol"],
    "effective_date": ["effective_date", "date", "snapshot_date", "as_of_date"],
    "roe": ["roe", "return_on_equity", "return on equity"],
    "debt_to_equity": ["debt_to_equity", "de_ratio", "debt equity", "debt/equity"],
    "eps_growth_variability_5y": [
        "eps_growth_variability_5y",
        "eps_variability_5y",
        "eps growth variability 5y",
    ],
    "earnings_yield": ["earnings_yield", "earnings yield", "e_p", "ep"],
    "book_to_price": ["book_to_price", "book to price", "b_p", "bp"],
    "sales_to_price": ["sales_to_price", "sales to price", "s_p", "sp"],
    "dividend_yield": ["dividend_yield", "dividend yield"],
    "promoter_pledge_pct": ["promoter_pledge_pct", "promoter pledge pct", "pledged_pct"],
    "shares_outstanding": ["shares_outstanding", "shares outstanding"],
    "free_float_shares": ["free_float_shares", "free float shares"],
}


def write_fundamentals_template(data_root: str | Path = "data") -> tuple[Path, Path]:
    layout = DataLayout.from_root(data_root)
    layout.ensure()

    template_columns = list(FUNDAMENTAL_COLUMN_ALIASES.keys())
    pd.DataFrame(columns=template_columns).to_csv(layout.metadata_fundamentals_template, index=False)

    example = pd.DataFrame(
        [
            {
                "symbol": "RELIANCE",
                "effective_date": "2024-12-31",
                "roe": 0.143,
                "debt_to_equity": 0.38,
                "eps_growth_variability_5y": 0.27,
                "earnings_yield": 0.061,
                "book_to_price": 0.44,
                "sales_to_price": 1.31,
                "dividend_yield": 0.009,
                "promoter_pledge_pct": 0.0,
                "shares_outstanding": 6766000000,
                "free_float_shares": 3391000000,
            }
        ]
    )
    example.to_csv(layout.metadata_fundamentals_example, index=False)
    return layout.metadata_fundamentals_template, layout.metadata_fundamentals_example


def build_fundamentals_csv(
    raw_dir: str | Path | None = None,
    output_csv: str | Path | None = None,
    data_root: str | Path = "data",
) -> Path:
    layout = DataLayout.from_root(data_root)
    layout.ensure()
    write_fundamentals_template(layout.root)

    source_dir = Path(raw_dir) if raw_dir else layout.raw_fundamentals
    files = sorted(
        [
            path
            for path in source_dir.rglob("*")
            if path.is_file() and path.suffix.lower() in {".csv", ".xlsx", ".xls"}
        ]
    )
    if not files:
        raise ValueError(
            "No raw fundamentals files found in "
            f"{source_dir}. Run seed_fundamentals_manifest.py, discover_fundamentals_manifest.py, "
            "and ingest_fundamentals_raw.py first, or place normalized snapshot CSVs in data/raw/fundamentals."
        )

    normalized: list[pd.DataFrame] = []
    skipped_files: dict[str, str] = {}
    for path in files:
        try:
            normalized.append(_normalize_fundamentals_file(path))
        except Exception as exc:
            skipped_files[str(path)] = str(exc)
    if not normalized:
        raise ValueError(
            "No usable fundamentals files found in "
            f"{source_dir}. Check data/metadata/fundamentals_build_metadata.json for skipped files, "
            "or provide normalized snapshot CSVs matching data/metadata/fundamentals_template.csv."
        )
    fundamentals = pd.concat(normalized, ignore_index=True)
    fundamentals = validate_fundamentals(fundamentals)
    fundamentals = (
        fundamentals.sort_values(["effective_date", "symbol", "source_file"])
        .drop_duplicates(subset=["effective_date", "symbol"], keep="last")
        .reset_index(drop=True)
    )

    output_path = Path(output_csv) if output_csv else layout.processed_fundamentals
    fundamentals.to_csv(output_path, index=False)
    latest = (
        fundamentals.sort_values(["symbol", "effective_date"])
        .groupby("symbol", as_index=False)
        .tail(1)
        .reset_index(drop=True)
    )
    latest.to_csv(layout.processed / "fundamentals_latest.csv", index=False)

    write_json(
        layout.metadata / "fundamentals_build_metadata.json",
        {
            "source_dir": str(source_dir),
            "files": [str(path) for path in files],
            "skipped_files": skipped_files,
            "rows": int(len(fundamentals)),
            "output_csv": str(output_path),
            "latest_csv": str(layout.processed / "fundamentals_latest.csv"),
        },
    )
    return output_path


def _normalize_fundamentals_file(path: Path) -> pd.DataFrame:
    frame = read_tabular_file(path)
    normalized: dict[str, pd.Series] = {}

    for target_column, candidates in FUNDAMENTAL_COLUMN_ALIASES.items():
        source_column = pick_column(frame, candidates)
        if source_column:
            normalized[target_column] = frame[source_column]

    if "symbol" not in normalized:
        raise ValueError(f"Could not find a symbol column in {path.name}")

    if "effective_date" in normalized:
        effective_dates = pd.to_datetime(normalized["effective_date"]).dt.normalize()
    else:
        effective_dates = pd.Series(infer_date_from_filename(path), index=frame.index)
    normalized["effective_date"] = effective_dates

    result = pd.DataFrame(normalized)
    result["symbol"] = result["symbol"].map(normalize_symbol)
    result["source_file"] = path.name

    missing = {
        column
        for column in [
            "roe",
            "debt_to_equity",
            "eps_growth_variability_5y",
            "earnings_yield",
            "book_to_price",
            "sales_to_price",
            "dividend_yield",
            "promoter_pledge_pct",
        ]
        if column not in result.columns
    }
    if missing:
        raise ValueError(f"{path.name} is missing required fundamentals columns: {sorted(missing)}")
    return result
