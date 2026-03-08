from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from io import BytesIO, StringIO
import os
from pathlib import Path
import socket
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener
from zipfile import BadZipFile, ZipFile

import json
import pandas as pd

from equity_index_engine.data_contracts import validate_market_data
from equity_index_engine.providers.base import CalendarProvider, PriceProvider


class NseHttpClient:
    BASE_HEADERS = {
        "user-agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36"
        ),
        "accept-language": "en-US,en;q=0.9",
        "accept": "text/html,application/json,text/csv,*/*",
    }

    def __init__(self) -> None:
        self._opener = self._build_opener()
        self._throttle_seconds = float(os.environ.get("EQUITY_INDEX_HTTP_DELAY_SECONDS", "3"))
        self._last_request_at = 0.0
        self._max_retries = max(1, int(os.environ.get("EQUITY_INDEX_HTTP_MAX_RETRIES", "4")))
        self._retry_backoff_seconds = float(os.environ.get("EQUITY_INDEX_HTTP_RETRY_BACKOFF_SECONDS", "2"))
        self._timeout_seconds = float(os.environ.get("EQUITY_INDEX_HTTP_TIMEOUT_SECONDS", "30"))

    def _build_opener(self):
        return build_opener()

    def reset_session(self) -> None:
        self._opener = self._build_opener()

    def _throttle(self) -> None:
        if self._throttle_seconds <= 0:
            return
        now = time.monotonic()
        elapsed = now - self._last_request_at
        remaining = self._throttle_seconds - elapsed
        if remaining > 0:
            time.sleep(remaining)

    def bootstrap_session(self) -> None:
        self.get_bytes("https://www.nseindia.com")

    def get_bytes(self, url: str, extra_headers: dict[str, str] | None = None) -> bytes:
        headers = dict(self.BASE_HEADERS)
        if extra_headers:
            headers.update(extra_headers)
        last_error: Exception | None = None

        for attempt in range(1, self._max_retries + 1):
            request = Request(url, headers=headers)
            try:
                self._throttle()
                response = self._opener.open(request, timeout=self._timeout_seconds)
                self._last_request_at = time.monotonic()
                return response.read()
            except HTTPError as exc:
                last_error = exc
                if exc.code == 404:
                    raise
                if exc.code in {401, 403} and attempt < self._max_retries:
                    self.reset_session()
                    self.bootstrap_session()
                    self._sleep_before_retry(attempt)
                    continue
                if attempt < self._max_retries:
                    self._sleep_before_retry(attempt)
                    continue
                raise
            except (URLError, ConnectionResetError, TimeoutError, socket.timeout) as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    raise
                self.reset_session()
                try:
                    self.bootstrap_session()
                except Exception:
                    pass
                self._sleep_before_retry(attempt)

        if last_error is not None:
            raise last_error
        raise RuntimeError(f"Failed to fetch {url}")

    def _sleep_before_retry(self, attempt: int) -> None:
        delay = max(self._retry_backoff_seconds, 0.0) * attempt
        if delay > 0:
            time.sleep(delay)

    def get_json(self, url: str) -> dict:
        payload = self.get_bytes(url, extra_headers={"accept": "application/json"})
        return json.loads(payload.decode("utf-8"))


@dataclass(slots=True)
class NseHolidayCalendarProvider(CalendarProvider):
    cache_dir: str | Path = ".cache/nse/holidays"
    observed_trading_days: pd.DatetimeIndex | None = None

    HOLIDAY_API = "https://www.nseindia.com/api/holiday-master?type=trading"

    def __post_init__(self) -> None:
        self.cache_dir = Path(self.cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.http = NseHttpClient()
        if self.observed_trading_days is not None:
            self.observed_trading_days = pd.DatetimeIndex(
                pd.to_datetime(self.observed_trading_days)
            ).normalize().sort_values()

    def get_business_days(self, start_date: date, end_date: date) -> pd.DatetimeIndex:
        start = pd.Timestamp(start_date).normalize()
        end = pd.Timestamp(end_date).normalize()

        if self.observed_trading_days is not None and not self.observed_trading_days.empty:
            mask = (self.observed_trading_days >= start) & (self.observed_trading_days <= end)
            observed = self.observed_trading_days[mask]
            if not observed.empty:
                return observed

        holidays: set[pd.Timestamp] = set()
        for year in range(start.year, end.year + 1):
            holidays.update(self._load_holidays_for_year(year))

        weekdays = pd.bdate_range(start=start, end=end)
        business_days = [day for day in weekdays if day not in holidays]
        return pd.DatetimeIndex(business_days)

    def _load_holidays_for_year(self, year: int) -> set[pd.Timestamp]:
        cache_path = self.cache_dir / f"{year}.csv"
        if cache_path.exists():
            frame = pd.read_csv(cache_path)
            return set(pd.to_datetime(frame["date"]).dt.normalize())

        self.http.bootstrap_session()
        payload = self.http.get_json(self.HOLIDAY_API)
        records = payload.get("CBM", payload.get("data", []))
        frame = pd.DataFrame(records)
        if frame.empty:
            raise ValueError("NSE holiday response was empty")
        frame["tradingDate"] = pd.to_datetime(frame["tradingDate"], errors="coerce")
        frame = frame[frame["tradingDate"].dt.year == year].copy()
        frame = frame.rename(columns={"tradingDate": "date"})
        frame[["date"]].to_csv(cache_path, index=False)
        return set(frame["date"].dt.normalize())


@dataclass(slots=True)
class NseBhavcopyPriceProvider(PriceProvider):
    cache_dir: str | Path = ".cache/nse/bhavcopy"
    corporate_actions: pd.DataFrame | None = None
    strict_failures: bool = False
    failed_downloads: list[dict[str, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.cache_dir = Path(self.cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.http = NseHttpClient()
        if self.corporate_actions is not None:
            self.corporate_actions = self.corporate_actions.copy()
            self.corporate_actions["ex_date"] = pd.to_datetime(self.corporate_actions["ex_date"]).dt.normalize()

    def get_market_data(
        self,
        symbols: list[str],
        start_date: date,
        end_date: date,
    ) -> pd.DataFrame:
        self.failed_downloads = []
        try:
            self.http.bootstrap_session()
        except Exception:
            pass
        frames: list[pd.DataFrame] = []
        for trading_day in pd.bdate_range(start=start_date, end=end_date):
            try:
                frame = self._load_bhavcopy(trading_day)
            except Exception as exc:
                self.failed_downloads.append(
                    {
                        "date": trading_day.strftime("%Y-%m-%d"),
                        "error": str(exc),
                    }
                )
                if self.strict_failures:
                    raise
                continue
            if frame.empty:
                continue
            frame = frame[frame["symbol"].isin(symbols)].copy()
            if not frame.empty:
                frames.append(frame)

        if not frames:
            empty = pd.DataFrame(columns=["date", "symbol", "close", "adj_close", "volume", "traded_value"])
            return validate_market_data(empty)

        market_data = pd.concat(frames, ignore_index=True)
        market_data = self._apply_adjustments(market_data)
        market_data = market_data.sort_values(["symbol", "date"]).reset_index(drop=True)
        return validate_market_data(market_data)

    def _load_bhavcopy(self, trading_day: pd.Timestamp) -> pd.DataFrame:
        cache_path = self.cache_dir / f"{trading_day:%Y-%m-%d}.csv"
        if cache_path.exists():
            return pd.read_csv(cache_path, parse_dates=["date", "listing_date"])

        month_token = trading_day.strftime("%b").upper()
        archive_url = (
            "https://nsearchives.nseindia.com/content/historical/EQUITIES/"
            f"{trading_day:%Y}/{month_token}/cm{trading_day:%d%b%Y}bhav.csv.zip"
        )
        try:
            payload = self.http.get_bytes(archive_url)
        except HTTPError as exc:
            if exc.code == 404:
                return pd.DataFrame()
            raise

        try:
            with ZipFile(BytesIO(payload)) as archive:
                csv_name = archive.namelist()[0]
                raw = archive.read(csv_name)
        except BadZipFile as exc:
            raise ValueError(
                f"NSE bhavcopy response for {trading_day:%Y-%m-%d} was not a zip archive"
            ) from exc

        frame = pd.read_csv(StringIO(raw.decode("utf-8")))
        frame = frame.rename(
            columns={
                "SYMBOL": "symbol",
                "CLOSE": "close",
                "TOTTRDQTY": "volume",
                "TOTTRDVAL": "traded_value",
            }
        )
        frame = frame[frame["SERIES"] == "EQ"].copy()
        frame["date"] = trading_day.normalize()
        frame["adj_close"] = frame["close"]
        frame["listing_date"] = pd.NaT
        frame["is_fo_eligible"] = False
        frame["upper_circuit_hit"] = False
        frame["lower_circuit_hit"] = False
        frame["free_float_shares"] = pd.NA
        keep_columns = [
            "date",
            "symbol",
            "close",
            "adj_close",
            "volume",
            "traded_value",
            "listing_date",
            "is_fo_eligible",
            "upper_circuit_hit",
            "lower_circuit_hit",
            "free_float_shares",
        ]
        frame = frame[keep_columns]
        frame.to_csv(cache_path, index=False)
        return frame

    def _apply_adjustments(self, market_data: pd.DataFrame) -> pd.DataFrame:
        if self.corporate_actions is None or self.corporate_actions.empty:
            return market_data

        result = market_data.copy()
        result["adj_close"] = result["close"].astype(float)
        for symbol, actions in self.corporate_actions.groupby("symbol"):
            mask = result["symbol"] == symbol
            if not mask.any():
                continue
            for _, action in actions.sort_values("ex_date", ascending=False).iterrows():
                factor = float(action.get("price_factor", 1.0))
                ex_date = pd.Timestamp(action["ex_date"])
                if factor <= 0:
                    continue
                result.loc[mask & (result["date"] < ex_date), "adj_close"] /= factor
        return result
