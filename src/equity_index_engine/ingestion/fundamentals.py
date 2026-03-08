from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from urllib.parse import urlencode, urljoin

import pandas as pd

from equity_index_engine.data_layout import DataLayout
from equity_index_engine.ingestion.common import fetch_bytes, safe_filename_from_url, validate_official_url
from equity_index_engine.pipelines.common import write_json
from equity_index_engine.providers.nse import NseHttpClient


MANIFEST_COLUMNS = [
    "symbol",
    "effective_date",
    "document_kind",
    "source_type",
    "url",
    "announcement_date",
    "source_title",
    "api_source",
    "discovery_status",
    "notes",
]

DISCOVERABLE_DOCUMENT_KINDS = (
    "financial_results",
    "shareholding_pattern",
    "promoter_pledge",
)

ANNOUNCEMENT_API_CANDIDATES = (
    "https://www.nseindia.com/api/corporate-announcements",
    "https://www.nseindia.com/api/corporate-filings-announcements",
)

DOCUMENT_KEYWORDS = {
    "financial_results": (
        "financial result",
        "financial results",
        "results",
        "outcome of board meeting",
        "unaudited financial results",
        "audited financial results",
    ),
    "shareholding_pattern": (
        "shareholding pattern",
        "share holding pattern",
        "statement showing shareholding pattern",
    ),
    "promoter_pledge": (
        "regulation 31",
        "reg 31",
        "encumbrance",
        "pledge",
        "promoter/promoter group",
    ),
}


@dataclass(slots=True)
class FundamentalsIngestionResult:
    manifest_path: Path
    downloaded_files: list[Path]
    extracted_tables: list[Path]


@dataclass(slots=True)
class DiscoveredDocument:
    symbol: str
    announcement_date: pd.Timestamp
    document_kind: str
    url: str
    source_type: str
    source_title: str
    api_source: str
    score_hint: int = 0


def seed_fundamentals_manifest(
    symbols: list[str],
    start_date: date,
    end_date: date,
    data_root: str | Path = "data",
    output_csv: str | Path | None = None,
) -> Path:
    layout = DataLayout.from_root(data_root)
    layout.ensure()
    output_path = Path(output_csv) if output_csv else layout.metadata / "fundamentals_ingest_manifest.csv"

    rows: list[dict[str, object]] = []
    for quarter_end in iter_quarter_ends(start_date, end_date):
        for symbol in sorted({symbol.strip().upper() for symbol in symbols if symbol.strip()}):
            for document_kind in DISCOVERABLE_DOCUMENT_KINDS:
                rows.append(
                    {
                        "symbol": symbol,
                        "effective_date": quarter_end.isoformat(),
                        "document_kind": document_kind,
                        "source_type": "",
                        "url": "",
                        "announcement_date": "",
                        "source_title": "",
                        "api_source": "",
                        "discovery_status": "pending",
                        "notes": "Auto-discover official NSE/NSE archive filing URLs, then ingest raw files.",
                    }
                )
    pd.DataFrame(rows, columns=MANIFEST_COLUMNS).to_csv(output_path, index=False)
    return output_path


def discover_fundamentals_manifest(
    manifest_csv: str | Path,
    data_root: str | Path = "data",
    http_client: NseHttpClient | None = None,
    json_fetcher=None,
) -> Path:
    layout = DataLayout.from_root(data_root)
    layout.ensure()
    manifest_path = Path(manifest_csv)
    manifest = _load_manifest_frame(manifest_path)

    unresolved = manifest["url"].astype(str).str.strip() == ""
    symbols = sorted(manifest.loc[unresolved, "symbol"].astype(str).str.upper().unique().tolist())
    discovery_metadata: dict[str, object] = {"symbols": {}, "manifest_csv": str(manifest_path)}
    client = http_client or NseHttpClient()

    for symbol in symbols:
        symbol_mask = (manifest["symbol"] == symbol) & unresolved
        symbol_rows = manifest[symbol_mask].copy()
        if symbol_rows.empty:
            continue
        start = pd.to_datetime(symbol_rows["effective_date"]).min() - pd.Timedelta(days=45)
        end = pd.to_datetime(symbol_rows["effective_date"]).max() + pd.Timedelta(days=90)
        documents = discover_symbol_documents(
            symbol=symbol,
            start_date=start.date(),
            end_date=end.date(),
            http_client=client,
            json_fetcher=json_fetcher,
        )
        discovery_metadata["symbols"][symbol] = {
            "candidate_count": len(documents),
            "date_window": [start.date().isoformat(), end.date().isoformat()],
        }
        for row_index, row in symbol_rows.iterrows():
            match = match_document_to_manifest_row(documents, row)
            if match is None:
                manifest.at[row_index, "discovery_status"] = "not_found"
                continue
            manifest.at[row_index, "source_type"] = match.source_type
            manifest.at[row_index, "url"] = match.url
            manifest.at[row_index, "announcement_date"] = match.announcement_date.date().isoformat()
            manifest.at[row_index, "source_title"] = match.source_title
            manifest.at[row_index, "api_source"] = match.api_source
            manifest.at[row_index, "discovery_status"] = "discovered"
    manifest.to_csv(manifest_path, index=False)
    write_json(layout.metadata / "fundamentals_discovery_metadata.json", discovery_metadata)
    return manifest_path


def ingest_fundamentals_from_manifest(
    manifest_csv: str | Path,
    data_root: str | Path = "data",
    fetcher=fetch_bytes,
) -> FundamentalsIngestionResult:
    layout = DataLayout.from_root(data_root)
    layout.ensure()
    manifest_path = Path(manifest_csv)
    manifest = _load_manifest_frame(manifest_path)

    for column in MANIFEST_COLUMNS[:-1]:
        if column in {"source_type", "url", "announcement_date", "source_title", "api_source", "discovery_status"}:
            continue
        if column not in manifest.columns:
            raise ValueError(f"Manifest is missing required column: {column}")

    downloaded_files: list[Path] = []
    extracted_tables: list[Path] = []
    downloads_root = layout.raw_fundamentals / "downloads"
    extracted_root = layout.raw_fundamentals / "extracted"
    downloads_root.mkdir(parents=True, exist_ok=True)
    extracted_root.mkdir(parents=True, exist_ok=True)

    for row in manifest.to_dict(orient="records"):
        url = str(row["url"]).strip()
        if not url:
            continue
        validate_official_url(url)
        symbol = str(row["symbol"]).strip().upper()
        effective_date = str(row["effective_date"]).strip()
        document_kind = str(row.get("document_kind", "manual")).strip().lower() or "manual"
        source_type = str(row["source_type"]).strip().lower() or infer_source_type(url)
        symbol_dir = downloads_root / symbol / effective_date / document_kind
        symbol_dir.mkdir(parents=True, exist_ok=True)

        filename = f"{effective_date}_{safe_filename_from_url(url)}"
        download_path = symbol_dir / filename
        download_path.write_bytes(fetcher(url))
        downloaded_files.append(download_path)

        if source_type in {"html", "ixbrl_html"}:
            extracted_tables.extend(
                extract_html_tables(
                    download_path=download_path,
                    output_dir=extracted_root / symbol / effective_date / document_kind,
                )
            )

    write_json(
        layout.metadata / "fundamentals_ingest_metadata.json",
        {
            "manifest_csv": str(manifest_path),
            "downloaded_files": [str(path) for path in downloaded_files],
            "extracted_tables": [str(path) for path in extracted_tables],
        },
    )
    return FundamentalsIngestionResult(
        manifest_path=manifest_path,
        downloaded_files=downloaded_files,
        extracted_tables=extracted_tables,
    )


def discover_symbol_documents(
    symbol: str,
    start_date: date,
    end_date: date,
    http_client: NseHttpClient | None = None,
    json_fetcher=None,
) -> list[DiscoveredDocument]:
    client = http_client or NseHttpClient()
    documents: list[DiscoveredDocument] = []
    seen: set[tuple[str, str, str]] = set()

    for base_url in ANNOUNCEMENT_API_CANDIDATES:
        for request_url in build_discovery_request_urls(base_url, symbol, start_date, end_date):
            try:
                payload = json_fetcher(request_url) if json_fetcher else client.get_json(request_url)
            except Exception:
                continue
            for document in normalize_discovery_payload(payload, symbol=symbol, api_source=base_url):
                dedupe_key = (document.document_kind, document.announcement_date.date().isoformat(), document.url)
                if dedupe_key in seen:
                    continue
                seen.add(dedupe_key)
                documents.append(document)
        if documents:
            break
    return documents


def build_discovery_request_urls(base_url: str, symbol: str, start_date: date, end_date: date) -> list[str]:
    date_from = start_date.strftime("%d-%m-%Y")
    date_to = end_date.strftime("%d-%m-%Y")
    variants = [
        {"index": "equities", "symbol": symbol, "from_date": date_from, "to_date": date_to},
        {"index": "equities", "symbol": symbol, "fromDate": date_from, "toDate": date_to},
        {"symbol": symbol, "from_date": date_from, "to_date": date_to},
    ]
    return [f"{base_url}?{urlencode(params)}" for params in variants]


def normalize_discovery_payload(payload, symbol: str, api_source: str) -> list[DiscoveredDocument]:
    records = extract_records(payload)
    documents: list[DiscoveredDocument] = []
    for record in records:
        announcement_date = parse_record_date(record)
        if announcement_date is None:
            continue
        title = record_title(record)
        urls = record_urls(record)
        if not urls:
            continue
        kinds = classify_document_kinds(title)
        if not kinds:
            continue
        for document_kind in kinds:
            best_url = choose_preferred_url(urls, document_kind)
            source_type = infer_source_type(best_url)
            documents.append(
                DiscoveredDocument(
                    symbol=symbol,
                    announcement_date=announcement_date,
                    document_kind=document_kind,
                    url=best_url,
                    source_type=source_type,
                    source_title=title,
                    api_source=api_source,
                    score_hint=score_title_hint(title, document_kind),
                )
            )
    return documents


def extract_records(payload) -> list[dict]:
    if isinstance(payload, list):
        return [record for record in payload if isinstance(record, dict)]
    if isinstance(payload, dict):
        for key in ("data", "records", "announcements", "corporates", "results"):
            if key in payload and isinstance(payload[key], list):
                return [record for record in payload[key] if isinstance(record, dict)]
    return []


def parse_record_date(record: dict) -> pd.Timestamp | None:
    for key in (
        "announcementDate",
        "an_dt",
        "broadCastDate",
        "broadcastDate",
        "date",
        "submittedDate",
        "attchmntDate",
        "createdAt",
    ):
        value = record.get(key)
        if value in (None, ""):
            continue
        parsed = pd.to_datetime(value, errors="coerce", dayfirst=True)
        if not pd.isna(parsed):
            return parsed.normalize()
    return None


def record_title(record: dict) -> str:
    parts = []
    for key in ("subject", "headline", "sm_name", "desc", "details", "title", "fileName"):
        value = record.get(key)
        if value not in (None, ""):
            parts.append(str(value))
    return " | ".join(parts)


def record_urls(record: dict) -> list[str]:
    urls: list[str] = []
    for key in ("attchmntFile", "attachment", "url", "fileUrl", "xbrl", "xbrlFile"):
        value = record.get(key)
        if value in (None, ""):
            continue
        if isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    urls.append(normalize_official_url(item))
        elif isinstance(value, str):
            urls.append(normalize_official_url(value))
    deduped = []
    seen = set()
    for url in urls:
        if url not in seen:
            seen.add(url)
            deduped.append(url)
    return deduped


def normalize_official_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    return urljoin("https://www.nseindia.com", cleaned)


def classify_document_kinds(title: str) -> list[str]:
    lower_title = title.lower()
    matched = [
        kind
        for kind, keywords in DOCUMENT_KEYWORDS.items()
        if any(keyword in lower_title for keyword in keywords)
    ]
    return matched


def choose_preferred_url(urls: list[str], document_kind: str) -> str:
    def score(url: str) -> tuple[int, int]:
        lower = url.lower()
        html_like = int(lower.endswith((".html", ".htm", ".xhtml")) or "xbrl" in lower)
        pdf_like = int(lower.endswith(".pdf"))
        spreadsheet_like = int(lower.endswith((".csv", ".xls", ".xlsx")))
        if document_kind == "financial_results":
            return (html_like * 3 + spreadsheet_like * 2 + pdf_like, -len(lower))
        return (spreadsheet_like * 3 + html_like * 2 + pdf_like, -len(lower))

    return max(urls, key=score)


def score_title_hint(title: str, document_kind: str) -> int:
    lower_title = title.lower()
    score = 0
    for keyword in DOCUMENT_KEYWORDS.get(document_kind, ()):
        if keyword in lower_title:
            score += 3
    if "newspaper" in lower_title:
        score -= 2
    if "publication" in lower_title:
        score -= 1
    return score


def match_document_to_manifest_row(
    documents: list[DiscoveredDocument],
    manifest_row: pd.Series,
) -> DiscoveredDocument | None:
    effective_date = pd.Timestamp(manifest_row["effective_date"]).normalize()
    document_kind = str(manifest_row.get("document_kind", "")).strip().lower()
    candidates = [doc for doc in documents if doc.document_kind == document_kind]
    if not candidates:
        return None

    def score(document: DiscoveredDocument) -> tuple[int, int, int]:
        delta_days = (document.announcement_date - effective_date).days
        in_window = -30 <= delta_days <= 90
        after_period_end = delta_days >= 0
        closeness = -abs(delta_days)
        bonus = document.score_hint + (4 if in_window else 0) + (2 if after_period_end else 0)
        return (bonus, closeness, -delta_days)

    viable = [doc for doc in candidates if -45 <= (doc.announcement_date - effective_date).days <= 120]
    if not viable:
        viable = candidates
    return max(viable, key=score)


def _load_manifest_frame(path: Path) -> pd.DataFrame:
    manifest = pd.read_csv(path, dtype=str).fillna("")
    for column in MANIFEST_COLUMNS:
        if column not in manifest.columns:
            manifest[column] = ""
    manifest = manifest[MANIFEST_COLUMNS].copy()
    if "document_kind" in manifest.columns:
        manifest["document_kind"] = manifest["document_kind"].replace("", "financial_results")
    if "discovery_status" in manifest.columns:
        manifest["discovery_status"] = manifest["discovery_status"].replace("", "pending")
    return manifest


def infer_source_type(url: str) -> str:
    suffix = Path(safe_filename_from_url(url)).suffix.lower()
    if suffix in {".csv", ".xls", ".xlsx"}:
        return suffix.lstrip(".")
    return "html"


def extract_html_tables(download_path: Path, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    content = download_path.read_text(encoding="utf-8", errors="ignore")
    try:
        tables = pd.read_html(StringIO(content))
    except (ValueError, ImportError):
        tables = parse_html_tables_fallback(content)
        if not tables:
            return []

    extracted: list[Path] = []
    for index, table in enumerate(tables, start=1):
        target = output_dir / f"{download_path.stem}_table{index:02d}.csv"
        table.to_csv(target, index=False)
        extracted.append(target)
    return extracted


def iter_quarter_ends(start_date: date, end_date: date) -> list[date]:
    quarter_months = (3, 6, 9, 12)
    cursor_year = start_date.year
    cursor_month = min(quarter_months, key=lambda month: abs(month - start_date.month))
    dates: list[date] = []

    for year in range(start_date.year, end_date.year + 1):
        for month in quarter_months:
            quarter_end = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
            quarter_date = quarter_end.date()
            if start_date <= quarter_date <= end_date:
                dates.append(quarter_date)
    return dates


class _SimpleHtmlTableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tables: list[list[list[str]]] = []
        self._current_table: list[list[str]] | None = None
        self._current_row: list[str] | None = None
        self._current_cell: list[str] | None = None
        self._in_cell = False

    def handle_starttag(self, tag: str, attrs) -> None:
        lower_tag = tag.lower()
        if lower_tag == "table":
            self._current_table = []
        elif lower_tag == "tr" and self._current_table is not None:
            self._current_row = []
        elif lower_tag in {"td", "th"} and self._current_row is not None:
            self._current_cell = []
            self._in_cell = True

    def handle_endtag(self, tag: str) -> None:
        lower_tag = tag.lower()
        if lower_tag in {"td", "th"} and self._current_row is not None and self._current_cell is not None:
            self._current_row.append("".join(self._current_cell).strip())
            self._current_cell = None
            self._in_cell = False
        elif lower_tag == "tr" and self._current_table is not None and self._current_row is not None:
            if self._current_row:
                self._current_table.append(self._current_row)
            self._current_row = None
        elif lower_tag == "table" and self._current_table is not None:
            if self._current_table:
                self.tables.append(self._current_table)
            self._current_table = None

    def handle_data(self, data: str) -> None:
        if self._in_cell and self._current_cell is not None:
            self._current_cell.append(data)


def parse_html_tables_fallback(content: str) -> list[pd.DataFrame]:
    parser = _SimpleHtmlTableParser()
    parser.feed(content)
    frames: list[pd.DataFrame] = []
    for table in parser.tables:
        if not table:
            continue
        header, *rows = table
        if rows:
            frames.append(pd.DataFrame(rows, columns=header))
        else:
            frames.append(pd.DataFrame(table))
    return frames
