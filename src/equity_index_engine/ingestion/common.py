from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from equity_index_engine.providers.nse import NseHttpClient


OFFICIAL_DOMAINS = {
    "www.niftyindices.com",
    "niftyindices.com",
    "www.nseindia.com",
    "nseindia.com",
    "nsearchives.nseindia.com",
}


def validate_official_url(url: str) -> None:
    hostname = (urlparse(url).hostname or "").lower()
    if hostname not in OFFICIAL_DOMAINS:
        raise ValueError(f"Refusing to download from non-official domain: {url}")


def fetch_bytes(url: str, client: NseHttpClient | None = None) -> bytes:
    validate_official_url(url)
    http = client or NseHttpClient()
    return http.get_bytes(url)


def safe_filename_from_url(url: str) -> str:
    path = urlparse(url).path
    name = Path(path).name
    return name or "download.bin"
