from __future__ import annotations

import io
import shutil
import sys
import unittest
from datetime import date
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from equity_index_engine.ingestion.fundamentals import (
    discover_fundamentals_manifest,
    ingest_fundamentals_from_manifest,
    seed_fundamentals_manifest,
)
from equity_index_engine.ingestion.universe import ingest_universe_raw_data
from equity_index_engine.pipelines.fundamentals import build_fundamentals_csv
from equity_index_engine.pipelines.universe import build_universe_csv


class IngestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_root = ROOT / "tests" / "_tmp_ingestion"
        shutil.rmtree(self.temp_root, ignore_errors=True)
        self.temp_root.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.temp_root, ignore_errors=True)

    def test_universe_ingestor_downloads_and_extracts_archives(self) -> None:
        def fake_fetch(url: str) -> bytes:
            if url.endswith("ind_nifty500list.csv"):
                return b"snapshot_date,symbol\n2024-12-31,RELIANCE\n"
            if url.endswith("indices_dataJan2008.zip"):
                buffer = io.BytesIO()
                with ZipFile(buffer, "w") as archive:
                    archive.writestr(
                        "nifty500_2008-01-31.csv",
                        "snapshot_date,symbol,company_name\n2008-01-31,RELIANCE,Reliance Industries\n",
                    )
                return buffer.getvalue()
            raise ValueError(url)

        result = ingest_universe_raw_data(
            start_month=date(2008, 1, 1),
            end_month=date(2008, 1, 1),
            data_root=self.temp_root,
            fetcher=fake_fetch,
        )

        self.assertTrue(result.constituent_csv.exists())
        self.assertEqual(len(result.downloaded_archives), 1)
        self.assertEqual(len(result.extracted_files), 1)
        self.assertEqual(len(result.rejected_payloads), 0)

        built = pd.read_csv(build_universe_csv(data_root=self.temp_root))
        self.assertIn("RELIANCE", built["symbol"].tolist())

    def test_universe_ingestor_skips_html_payloads(self) -> None:
        def fake_fetch(url: str) -> bytes:
            if url.endswith("ind_nifty500list.csv"):
                return b"snapshot_date,symbol\n2024-12-31,RELIANCE\n"
            return b"<!DOCTYPE html><html><body>Not Found</body></html>"

        result = ingest_universe_raw_data(
            start_month=date(2008, 1, 1),
            end_month=date(2008, 1, 1),
            data_root=self.temp_root,
            fetcher=fake_fetch,
        )

        self.assertEqual(len(result.downloaded_archives), 0)
        self.assertEqual(len(result.extracted_files), 0)
        self.assertEqual(len(result.rejected_payloads), 1)
        self.assertTrue(result.rejected_payloads[0].suffix == ".html")

    def test_fundamentals_manifest_seed_and_ingest(self) -> None:
        manifest = seed_fundamentals_manifest(
            symbols=["RELIANCE"],
            start_date=date(2024, 10, 1),
            end_date=date(2024, 12, 31),
            data_root=self.temp_root,
        )
        frame = pd.read_csv(manifest, dtype=str).fillna("")
        self.assertSetEqual(set(frame["document_kind"]), {"financial_results", "shareholding_pattern", "promoter_pledge"})
        frame = frame[frame["document_kind"] == "financial_results"].copy()
        frame.loc[:, "source_type"] = "csv"
        frame.loc[:, "url"] = "https://www.nseindia.com/files/test_fundamentals.csv"
        frame.to_csv(manifest, index=False)

        csv_payload = (
            "symbol,effective_date,roe,debt_to_equity,eps_growth_variability_5y,earnings_yield,"
            "book_to_price,sales_to_price,dividend_yield,promoter_pledge_pct,shares_outstanding,free_float_shares\n"
            "RELIANCE,2024-12-31,0.14,0.38,0.27,0.061,0.44,1.31,0.009,0.0,6766000000,3391000000\n"
        ).encode("utf-8")

        result = ingest_fundamentals_from_manifest(
            manifest_csv=manifest,
            data_root=self.temp_root,
            fetcher=lambda url: csv_payload,
        )

        self.assertEqual(len(result.downloaded_files), 1)
        built = pd.read_csv(build_fundamentals_csv(data_root=self.temp_root))
        self.assertEqual(len(built), 1)
        self.assertEqual(built.iloc[0]["symbol"], "RELIANCE")

    def test_discover_fundamentals_manifest_auto_fills_urls(self) -> None:
        manifest = seed_fundamentals_manifest(
            symbols=["RELIANCE"],
            start_date=date(2024, 10, 1),
            end_date=date(2024, 12, 31),
            data_root=self.temp_root,
        )

        payload = {
            "data": [
                {
                    "subject": "Financial Results for quarter ended 31-Dec-2024",
                    "attchmntFile": "/reports/reliance_results_q3_2024.pdf",
                    "xbrl": "/reports/reliance_results_q3_2024.html",
                    "an_dt": "15-01-2025",
                },
                {
                    "subject": "Shareholding Pattern for quarter ended 31-Dec-2024",
                    "attchmntFile": "/reports/reliance_shareholding_q3_2024.pdf",
                    "an_dt": "20-01-2025",
                },
                {
                    "subject": "Disclosure under Regulation 31(4) for quarter ended 31-Dec-2024",
                    "attchmntFile": "/reports/reliance_pledge_q3_2024.pdf",
                    "an_dt": "22-01-2025",
                },
            ]
        }

        updated_manifest = discover_fundamentals_manifest(
            manifest_csv=manifest,
            data_root=self.temp_root,
            json_fetcher=lambda url: payload,
        )
        frame = pd.read_csv(updated_manifest, dtype=str).fillna("")
        self.assertTrue((frame["discovery_status"] == "discovered").all())
        financial_row = frame[frame["document_kind"] == "financial_results"].iloc[0]
        self.assertIn("reliance_results_q3_2024.html", financial_row["url"])
        self.assertEqual(financial_row["source_type"], "html")

    def test_fundamentals_html_ingest_extracts_tables(self) -> None:
        manifest = self.temp_root / "metadata" / "fundamentals_ingest_manifest.csv"
        manifest.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(
            [
                {
                    "symbol": "RELIANCE",
                    "effective_date": "2024-12-31",
                    "document_kind": "financial_results",
                    "source_type": "html",
                    "url": "https://www.nseindia.com/reports/test_ixbrl.html",
                    "announcement_date": "",
                    "source_title": "",
                    "api_source": "",
                    "discovery_status": "manual",
                    "notes": "",
                }
            ]
        ).to_csv(manifest, index=False)

        html = b"<table><tr><th>Metric</th><th>Value</th></tr><tr><td>ROE</td><td>0.14</td></tr></table>"
        result = ingest_fundamentals_from_manifest(
            manifest_csv=manifest,
            data_root=self.temp_root,
            fetcher=lambda url: html,
        )
        self.assertEqual(len(result.downloaded_files), 1)
        self.assertEqual(len(result.extracted_tables), 1)


if __name__ == "__main__":
    unittest.main()
