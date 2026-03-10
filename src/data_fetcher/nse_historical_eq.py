from __future__ import annotations

import argparse
import json
import time
from calendar import monthrange
from datetime import date, datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "prices" / "bhavcopy"

BOOTSTRAP_URLS = [
    "https://www.nseindia.com",
    "https://www.nseindia.com/report-detail/eq_security",
]

API_URL = "https://www.nseindia.com/api/historicalOR/generateSecurityWiseHistoricalData"

BASE_HEADERS = {
    "accept": "*/*",
    "accept-language": "en-US,en;q=0.9",
    "referer": "https://www.nseindia.com/report-detail/eq_security",
    "sec-ch-ua": '"Chromium";v="145", "Not:A-Brand";v="99", "DuckDuckGo";v="145"',
    "sec-ch-ua-mobile": "?0",
    "sec-ch-ua-platform": '"Windows"',
    "sec-fetch-dest": "empty",
    "sec-fetch-mode": "cors",
    "sec-fetch-site": "same-origin",
    "sec-gpc": "1",
    "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/145.0.0.0 Safari/537.36",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch NSE security-wise historical price/volume/deliverable data in 3-month windows."
    )
    parser.add_argument("--symbol", required=True, help="Security symbol, for example RELIANCE.")
    parser.add_argument("--from-date", required=True, help="Inclusive start date in YYYY-MM-DD.")
    parser.add_argument("--to-date", required=True, help="Inclusive end date in YYYY-MM-DD.")
    parser.add_argument("--series", default="EQ")
    parser.add_argument("--data-type", default="priceVolumeDeliverable")
    parser.add_argument("--raw-dir", default=str(RAW_DIR))
    parser.add_argument("--delay-seconds", type=float, default=2.0)
    return parser


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def format_nse_date(value: date) -> str:
    return value.strftime("%d-%m-%Y")


def add_months(value: date, months: int) -> date:
    total_months = (value.year * 12 + (value.month - 1)) + months
    year = total_months // 12
    month = (total_months % 12) + 1
    day = min(value.day, monthrange(year, month)[1])
    return date(year, month, day)


def chunk_date_ranges(start_date: date, end_date: date, months_per_chunk: int = 3) -> list[tuple[date, date]]:
    ranges: list[tuple[date, date]] = []
    cursor = start_date
    while cursor <= end_date:
        next_start = add_months(cursor, months_per_chunk)
        chunk_end = min(next_start - timedelta(days=1), end_date)
        ranges.append((cursor, chunk_end))
        cursor = chunk_end + timedelta(days=1)
    return ranges


class NseClient:
    def __init__(self, delay_seconds: float = 2.0) -> None:
        self.delay_seconds = max(delay_seconds, 0.0)
        self.cookie_jar = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.cookie_jar))
        self._last_request_at = 0.0

    def _sleep_if_needed(self) -> None:
        if self.delay_seconds <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        remaining = self.delay_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        merged_headers = dict(BASE_HEADERS)
        if headers:
            merged_headers.update(headers)
        request = Request(url, headers=merged_headers)
        self._sleep_if_needed()
        with self.opener.open(request, timeout=30) as response:
            payload = response.read().decode("utf-8")
        self._last_request_at = time.monotonic()
        return payload

    def get_json(self, url: str, headers: dict[str, str] | None = None) -> dict:
        payload = self.get_text(url, headers=headers)
        return json.loads(payload)

    def bootstrap(self) -> None:
        for url in BOOTSTRAP_URLS:
            self.get_text(url, headers={"accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"})


def build_request_url(symbol: str, start_date: date, end_date: date, series: str, data_type: str) -> str:
    query = urlencode(
        {
            "from": format_nse_date(start_date),
            "to": format_nse_date(end_date),
            "symbol": symbol,
            "type": data_type,
            "series": series,
        }
    )
    return f"{API_URL}?{query}"


def fetch_window(
    client: NseClient,
    symbol: str,
    start_date: date,
    end_date: date,
    series: str,
    data_type: str,
) -> dict:
    url = build_request_url(symbol=symbol, start_date=start_date, end_date=end_date, series=series, data_type=data_type)
    return client.get_json(url)


def raw_json_path(raw_dir: Path, symbol: str, start_date: date, end_date: date) -> Path:
    return raw_dir / f"{symbol}_{start_date.isoformat()}_{end_date.isoformat()}.json"


def save_raw_payload(payload: dict, raw_dir: Path, symbol: str, start_date: date, end_date: date) -> Path:
    raw_dir.mkdir(parents=True, exist_ok=True)
    output_path = raw_json_path(raw_dir, symbol, start_date, end_date)
    output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return output_path


def fetch_symbol_history(
    symbol: str,
    start_date: date,
    end_date: date,
    series: str,
    data_type: str,
    raw_dir: Path,
    delay_seconds: float,
) -> list[Path]:
    normalized_symbol = symbol.strip().upper()
    client = NseClient(delay_seconds=delay_seconds)
    client.bootstrap()

    saved_files: list[Path] = []
    for chunk_start, chunk_end in chunk_date_ranges(start_date, end_date, months_per_chunk=3):
        payload = fetch_window(
            client=client,
            symbol=normalized_symbol,
            start_date=chunk_start,
            end_date=chunk_end,
            series=series,
            data_type=data_type,
        )
        saved_files.append(
            save_raw_payload(
                payload=payload,
                raw_dir=raw_dir,
                symbol=normalized_symbol,
                start_date=chunk_start,
                end_date=chunk_end,
            )
        )
    return saved_files


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    start_date = parse_iso_date(args.from_date)
    end_date = parse_iso_date(args.to_date)
    if start_date > end_date:
        raise ValueError("--from-date must be on or before --to-date")

    raw_dir = Path(args.raw_dir)
    saved_files = fetch_symbol_history(
        symbol=args.symbol,
        start_date=start_date,
        end_date=end_date,
        series=args.series,
        data_type=args.data_type,
        raw_dir=raw_dir,
        delay_seconds=args.delay_seconds,
    )
    for saved_file in saved_files:
        print(f"Saved {saved_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
