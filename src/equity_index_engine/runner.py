from __future__ import annotations

import argparse
import json
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from equity_index_engine.config import MQVLvStrategyConfig, WeightMode
from equity_index_engine.providers import (
    CsvFundamentalsProvider,
    CsvPriceProvider,
    CsvUniverseProvider,
    NseBhavcopyPriceProvider,
    NseHolidayCalendarProvider,
    StaticCalendarProvider,
)
from equity_index_engine.strategy import MQVLvIndexStrategy


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the Top-10 Nifty 500 MQVLv index backtest or daily refresh."
    )
    parser.add_argument("--mode", choices=["backtest", "daily"], default="backtest")
    parser.add_argument("--universe-csv", required=True, help="Point-in-time Nifty 500 membership CSV.")
    parser.add_argument("--fundamentals-csv", required=True, help="Point-in-time fundamentals CSV.")
    parser.add_argument(
        "--prices-csv",
        help="Daily market data CSV. If omitted, NSE bhavcopy archive fetch is used.",
    )
    parser.add_argument(
        "--business-days-csv",
        help="Optional trading calendar CSV with a date column. If omitted and prices CSV is supplied, dates are derived from prices.",
    )
    parser.add_argument(
        "--corporate-actions-csv",
        help="Optional corporate actions CSV with symbol, ex_date, and price_factor columns.",
    )
    parser.add_argument("--start-date", default="2008-01-01")
    parser.add_argument(
        "--end-date",
        help="End date in YYYY-MM-DD. Defaults to today. Daily mode ignores future dates.",
    )
    parser.add_argument("--output-dir", help="Directory to write output datasets.")
    parser.add_argument(
        "--weight-modes",
        nargs="+",
        choices=[mode.value for mode in WeightMode],
        default=[mode.value for mode in WeightMode],
        help="Weight modes to publish.",
    )
    parser.add_argument("--selection-count", type=int, default=10)
    parser.add_argument("--candidate-count-per-factor", type=int, default=25)
    parser.add_argument("--review-business-day", type=int, default=5)
    parser.add_argument("--roll-days", type=int, default=3)
    return parser


def parse_iso_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def load_date_series(csv_path: str | Path) -> pd.DatetimeIndex:
    frame = pd.read_csv(csv_path)
    for column in ["date", "business_date", "trading_date"]:
        if column in frame.columns:
            return pd.DatetimeIndex(pd.to_datetime(frame[column])).normalize().sort_values().unique()
    first_column = frame.columns[0]
    return pd.DatetimeIndex(pd.to_datetime(frame[first_column])).normalize().sort_values().unique()


def build_calendar_provider(args: argparse.Namespace):
    if args.business_days_csv:
        return StaticCalendarProvider(load_date_series(args.business_days_csv))
    if args.prices_csv:
        return StaticCalendarProvider(load_date_series(args.prices_csv))
    return NseHolidayCalendarProvider()


def build_price_provider(args: argparse.Namespace):
    if args.prices_csv:
        return CsvPriceProvider(args.prices_csv)
    corporate_actions = None
    if args.corporate_actions_csv:
        corporate_actions = pd.read_csv(args.corporate_actions_csv)
    return NseBhavcopyPriceProvider(corporate_actions=corporate_actions)


def build_config(args: argparse.Namespace, end_date: date) -> MQVLvStrategyConfig:
    return MQVLvStrategyConfig(
        start_date=parse_iso_date(args.start_date),
        selection_count=args.selection_count,
        candidate_count_per_factor=args.candidate_count_per_factor,
        review_business_day=args.review_business_day,
        roll_days=args.roll_days,
        weight_modes=tuple(WeightMode(mode) for mode in args.weight_modes),
    )


def resolve_end_date(args: argparse.Namespace) -> date:
    if args.end_date:
        requested = parse_iso_date(args.end_date)
    else:
        requested = date.today()
    if args.mode == "daily":
        return min(requested, date.today())
    return requested


def resolve_output_dir(args: argparse.Namespace, end_date: date) -> Path:
    if args.output_dir:
        return Path(args.output_dir)
    if args.mode == "daily":
        return Path("outputs") / "daily" / end_date.isoformat()
    return Path("outputs") / "backtest" / f"{args.start_date}_to_{end_date.isoformat()}"


def write_outputs(
    output_dir: Path,
    args: argparse.Namespace,
    end_date: date,
    result,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    result.review_data.to_csv(output_dir / "review_data.csv", index=False)
    result.constituent_weights.to_csv(output_dir / "constituent_weights.csv", index=False)
    result.index_levels.to_csv(output_dir / "index_levels.csv", index=False)

    metadata = {
        "mode": args.mode,
        "start_date": args.start_date,
        "end_date": end_date.isoformat(),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "universe_csv": args.universe_csv,
        "fundamentals_csv": args.fundamentals_csv,
        "prices_csv": args.prices_csv,
        "business_days_csv": args.business_days_csv,
        "corporate_actions_csv": args.corporate_actions_csv,
        "weight_modes": args.weight_modes,
    }
    (output_dir / "run_metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")


def run_from_args(args: argparse.Namespace) -> Path:
    end_date = resolve_end_date(args)
    config = build_config(args, end_date)
    strategy = MQVLvIndexStrategy(
        config=config,
        calendar_provider=build_calendar_provider(args),
        universe_provider=CsvUniverseProvider(args.universe_csv),
        price_provider=build_price_provider(args),
        fundamentals_provider=CsvFundamentalsProvider(args.fundamentals_csv),
    )
    result = strategy.run(end_date=end_date)
    output_dir = resolve_output_dir(args, end_date)
    write_outputs(output_dir, args, end_date, result)
    return output_dir


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    output_dir = run_from_args(args)
    print(f"Wrote MQVLv outputs to {output_dir}")
    return 0
