from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True, frozen=True)
class DataLayout:
    root: Path
    raw: Path
    raw_prices: Path
    raw_universe: Path
    raw_fundamentals: Path
    processed: Path
    metadata: Path
    processed_price: Path
    processed_universe: Path
    processed_fundamentals: Path
    processed_business_days: Path
    processed_results: Path
    metadata_fundamentals_template: Path
    metadata_fundamentals_example: Path
    metadata_universe_example: Path

    @classmethod
    def from_root(cls, root: str | Path = "data") -> "DataLayout":
        root_path = Path(root)
        raw = root_path / "raw"
        processed = root_path / "processed"
        metadata = root_path / "metadata"
        return cls(
            root=root_path,
            raw=raw,
            raw_prices=raw / "prices",
            raw_universe=raw / "universe",
            raw_fundamentals=raw / "fundamentals",
            processed=processed,
            metadata=metadata,
            processed_price=processed / "price.csv",
            processed_universe=processed / "universe.csv",
            processed_fundamentals=processed / "fundamentals.csv",
            processed_business_days=processed / "business_days.csv",
            processed_results=processed / "index_runs",
            metadata_fundamentals_template=metadata / "fundamentals_template.csv",
            metadata_fundamentals_example=metadata / "fundamentals_example.csv",
            metadata_universe_example=metadata / "universe_file_example.csv",
        )

    def ensure(self) -> None:
        for path in [
            self.root,
            self.raw,
            self.raw_prices,
            self.raw_universe,
            self.raw_fundamentals,
            self.processed,
            self.metadata,
            self.processed_results,
        ]:
            path.mkdir(parents=True, exist_ok=True)
