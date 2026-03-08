from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from equity_index_engine.data_layout import DataLayout
from equity_index_engine.ingestion.common import fetch_bytes, safe_filename_from_url
from equity_index_engine.pipelines.common import write_json


CURRENT_CONSTITUENT_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"
WEIGHTAGE_ARCHIVE_URL_TEMPLATE = (
    "https://www.niftyindices.com/Indices_-_Market_Capitalisation_and_Weightage/"
    "indices_data{month}{year}.zip"
)


@dataclass(slots=True)
class UniverseIngestionResult:
    constituent_csv: Path
    downloaded_archives: list[Path]
    extracted_files: list[Path]
    failed_urls: list[str]
    rejected_payloads: list[Path]


def ingest_universe_raw_data(
    start_month: date,
    end_month: date,
    data_root: str | Path = "data",
    fetcher=fetch_bytes,
) -> UniverseIngestionResult:
    layout = DataLayout.from_root(data_root)
    layout.ensure()

    raw_root = layout.raw_universe
    current_dir = raw_root / "current"
    archive_dir = raw_root / "weightage_archives"
    extracted_dir = raw_root / "extracted"
    rejected_dir = raw_root / "rejected"
    current_dir.mkdir(parents=True, exist_ok=True)
    archive_dir.mkdir(parents=True, exist_ok=True)
    extracted_dir.mkdir(parents=True, exist_ok=True)
    rejected_dir.mkdir(parents=True, exist_ok=True)

    constituent_csv = current_dir / safe_filename_from_url(CURRENT_CONSTITUENT_URL)
    constituent_csv.write_bytes(fetcher(CURRENT_CONSTITUENT_URL))

    downloaded_archives: list[Path] = []
    extracted_files: list[Path] = []
    failed_urls: list[str] = []
    rejected_payloads: list[Path] = []

    for month_start in iter_month_starts(start_month, end_month):
        url = WEIGHTAGE_ARCHIVE_URL_TEMPLATE.format(month=month_start.strftime("%b"), year=month_start.strftime("%Y"))
        target = archive_dir / month_start.strftime("%Y") / safe_filename_from_url(url)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            payload = fetcher(url)
        except Exception:
            failed_urls.append(url)
            continue
        if not is_zip_payload(payload):
            try:
                if target.exists() and target.is_file():
                    target.unlink()
            except PermissionError:
                pass
            rejected_path = save_rejected_payload(
                payload=payload,
                output_dir=rejected_dir / month_start.strftime("%Y"),
                base_name=target.stem,
            )
            rejected_payloads.append(rejected_path)
            failed_urls.append(url)
            continue

        target.write_bytes(payload)
        downloaded_archives.append(target)
        try:
            extracted_files.extend(extract_archive(target, extracted_dir / month_start.strftime("%Y-%m")))
        except BadZipFile:
            rejected_path = save_rejected_payload(
                payload=payload,
                output_dir=rejected_dir / month_start.strftime("%Y"),
                base_name=target.stem,
            )
            rejected_payloads.append(rejected_path)
            failed_urls.append(url)
            if target.exists():
                target.unlink()

    write_json(
        layout.metadata / "universe_ingest_metadata.json",
        {
            "start_month": start_month.isoformat(),
            "end_month": end_month.isoformat(),
            "current_constituent_csv": str(constituent_csv),
            "downloaded_archives": [str(path) for path in downloaded_archives],
            "extracted_files": [str(path) for path in extracted_files],
            "failed_urls": failed_urls,
            "rejected_payloads": [str(path) for path in rejected_payloads],
        },
    )

    return UniverseIngestionResult(
        constituent_csv=constituent_csv,
        downloaded_archives=downloaded_archives,
        extracted_files=extracted_files,
        failed_urls=failed_urls,
        rejected_payloads=rejected_payloads,
    )


def iter_month_starts(start_month: date, end_month: date):
    cursor = date(start_month.year, start_month.month, 1)
    last = date(end_month.year, end_month.month, 1)
    while cursor <= last:
        yield cursor
        if cursor.month == 12:
            cursor = date(cursor.year + 1, 1, 1)
        else:
            cursor = date(cursor.year, cursor.month + 1, 1)


def extract_archive(archive_path: Path, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with ZipFile(BytesIO(archive_path.read_bytes())) as archive:
        for member in archive.namelist():
            if member.endswith("/"):
                continue
            target = output_dir / Path(member).name
            target.write_bytes(archive.read(member))
            extracted.append(target)
    return extracted


def is_zip_payload(payload: bytes) -> bool:
    return payload.startswith(b"PK\x03\x04") or payload.startswith(b"PK\x05\x06") or payload.startswith(b"PK\x07\x08")


def infer_rejected_suffix(payload: bytes) -> str:
    preview = payload[:256].lstrip().lower()
    if preview.startswith(b"<!doctype html") or preview.startswith(b"<html"):
        return ".html"
    if preview.startswith(b"{") or preview.startswith(b"["):
        return ".json"
    if b"," in preview and b"\n" in preview:
        return ".csv"
    return ".bin"


def save_rejected_payload(payload: bytes, output_dir: Path, base_name: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"{base_name}{infer_rejected_suffix(payload)}"
    target.write_bytes(payload)
    return target
