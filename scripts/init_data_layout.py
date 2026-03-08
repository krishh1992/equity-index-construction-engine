from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.data_layout import DataLayout
from equity_index_engine.ingestion.fundamentals import MANIFEST_COLUMNS
from equity_index_engine.pipelines.fundamentals import write_fundamentals_template
import pandas as pd


def main() -> int:
    layout = DataLayout.from_root(ROOT / "data")
    layout.ensure()
    write_fundamentals_template(layout.root)
    if not layout.metadata_universe_example.exists():
        layout.metadata_universe_example.write_text(
            "snapshot_date,symbol,company_name,isin\n2024-12-31,RELIANCE,Reliance Industries,INE002A01018\n",
            encoding="utf-8",
        )
    ingest_manifest = layout.metadata / "fundamentals_ingest_manifest.csv"
    if not ingest_manifest.exists():
        pd.DataFrame(columns=MANIFEST_COLUMNS).to_csv(ingest_manifest, index=False)
    print(f"Initialized data layout under {layout.root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
