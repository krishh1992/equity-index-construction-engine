from __future__ import annotations

from datetime import date
from pathlib import Path

import pandas as pd

from equity_index_engine.data_contracts import validate_market_data, validate_universe
from equity_index_engine.data_layout import DataLayout
from equity_index_engine.pipelines.common import write_json
from equity_index_engine.providers.base import PriceProvider
from equity_index_engine.providers.nse import NseBhavcopyPriceProvider


def download_price_history(
    universe_csv: str | Path,
    start_date: date,
    end_date: date,
    data_root: str | Path = "data",
    output_csv: str | Path | None = None,
    append: bool = True,
    corporate_actions_csv: str | Path | None = None,
    price_provider: PriceProvider | None = None,
) -> Path:
    layout = DataLayout.from_root(data_root)
    layout.ensure()

    universe = validate_universe(pd.read_csv(universe_csv))
    symbols = sorted(universe["symbol"].astype(str).str.upper().unique().tolist())
    if not symbols:
        raise ValueError("Universe file does not contain any symbols")

    corporate_actions = None
    if corporate_actions_csv:
        corporate_actions = pd.read_csv(corporate_actions_csv)

    provider = price_provider or NseBhavcopyPriceProvider(
        cache_dir=layout.raw_prices / "bhavcopy",
        corporate_actions=corporate_actions,
    )
    market_data = provider.get_market_data(symbols=symbols, start_date=start_date, end_date=end_date)
    failed_downloads = getattr(provider, "failed_downloads", [])
    if market_data.empty and failed_downloads:
        write_json(
            layout.metadata / "price_build_metadata.json",
            {
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "rows": 0,
                "symbols": len(symbols),
                "output_csv": str(output_csv or layout.processed_price),
                "business_days_csv": str(layout.processed_business_days),
                "failed_downloads": failed_downloads,
                "failure_reason": "No market data could be downloaded for the requested range.",
            },
        )
        raise ValueError(
            "No market data could be downloaded from NSE for the requested range. "
            "See data/metadata/price_build_metadata.json for failed dates and retry details."
        )
    market_data = validate_market_data(market_data)

    output_path = Path(output_csv) if output_csv else layout.processed_price
    if append and output_path.exists():
        existing = validate_market_data(pd.read_csv(output_path))
        market_data = pd.concat([existing, market_data], ignore_index=True)

    market_data = (
        market_data.sort_values(["date", "symbol"])
        .drop_duplicates(subset=["date", "symbol"], keep="last")
        .reset_index(drop=True)
    )
    market_data.to_csv(output_path, index=False)

    business_days = pd.DataFrame({"date": market_data["date"].drop_duplicates().sort_values()})
    business_days.to_csv(layout.processed_business_days, index=False)

    write_json(
        layout.metadata / "price_build_metadata.json",
        {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "rows": int(len(market_data)),
            "symbols": len(symbols),
            "output_csv": str(output_path),
            "business_days_csv": str(layout.processed_business_days),
            "failed_downloads": failed_downloads,
            "failed_download_count": len(failed_downloads),
        },
    )
    return output_path
