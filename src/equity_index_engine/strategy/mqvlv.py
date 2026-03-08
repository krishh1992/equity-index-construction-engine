from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from equity_index_engine.config import MQVLvStrategyConfig, WeightMode
from equity_index_engine.data_contracts import StrategyRunResult
from equity_index_engine.providers.base import (
    CalendarProvider,
    FundamentalsProvider,
    PriceProvider,
    UniverseProvider,
)


@dataclass(slots=True)
class ReviewDefinition:
    review_date: pd.Timestamp
    effective_date: pd.Timestamp


class MQVLvIndexStrategy:
    def __init__(
        self,
        config: MQVLvStrategyConfig,
        calendar_provider: CalendarProvider,
        universe_provider: UniverseProvider,
        price_provider: PriceProvider,
        fundamentals_provider: FundamentalsProvider,
    ) -> None:
        self.config = config
        self.calendar_provider = calendar_provider
        self.universe_provider = universe_provider
        self.price_provider = price_provider
        self.fundamentals_provider = fundamentals_provider

    def run(self, end_date: date | None = None) -> StrategyRunResult:
        if end_date is None:
            end_date = date.today()

        start_timestamp = pd.Timestamp(self.config.start_date)
        calendar_start = self.config.start_date - timedelta(days=self.config.review_lookback_buffer_days)
        all_business_days = self.calendar_provider.get_business_days(calendar_start, end_date)
        trading_days = all_business_days[all_business_days >= start_timestamp]
        if trading_days.empty:
            raise ValueError("No business days available on or after strategy start date")

        review_schedule = self.build_review_schedule(all_business_days, trading_days[0], pd.Timestamp(end_date))
        universe_symbols = self._collect_universe_symbols(review_schedule)
        market_data = self.price_provider.get_market_data(
            symbols=sorted(universe_symbols),
            start_date=calendar_start,
            end_date=end_date,
        )
        market_data = self._prepare_market_data(market_data)
        review_data = self._run_reviews(review_schedule, market_data)
        constituent_weights = self._build_constituent_weights(review_data, trading_days)
        index_levels = self._build_index_levels(constituent_weights, market_data, trading_days)
        return StrategyRunResult(
            review_data=review_data,
            constituent_weights=constituent_weights,
            index_levels=index_levels,
        )

    def build_review_schedule(
        self,
        all_business_days: pd.DatetimeIndex,
        first_live_day: pd.Timestamp,
        end_date: pd.Timestamp,
    ) -> list[ReviewDefinition]:
        months = pd.Series(all_business_days).dt.to_period("M")
        schedule: list[ReviewDefinition] = []
        for period in months[months >= first_live_day.to_period("M")].drop_duplicates().sort_values():
            month_days = all_business_days[months == period]
            if len(month_days) < self.config.review_business_day:
                continue
            effective_date = month_days[self.config.review_business_day - 1]
            if effective_date < first_live_day or effective_date > end_date:
                continue
            prev_month_days = all_business_days[months == (period - 1)]
            if prev_month_days.empty:
                continue
            schedule.append(ReviewDefinition(review_date=prev_month_days[-1], effective_date=effective_date))
        return schedule

    def _collect_universe_symbols(self, review_schedule: list[ReviewDefinition]) -> set[str]:
        symbols: set[str] = set()
        for review in review_schedule:
            frame = self.universe_provider.get_universe(review.review_date.date())
            if "symbol" not in frame.columns:
                raise ValueError("Universe provider must return a 'symbol' column")
            symbols.update(frame["symbol"].astype(str).tolist())
        if not symbols:
            raise ValueError("Universe provider returned no symbols for the review schedule")
        return symbols

    def _prepare_market_data(self, market_data: pd.DataFrame) -> pd.DataFrame:
        if market_data.empty:
            raise ValueError("Price provider returned no market data")
        result = market_data.copy()
        result["date"] = pd.to_datetime(result["date"]).dt.normalize()
        if "listing_date" in result.columns:
            result["listing_date"] = pd.to_datetime(result["listing_date"]).dt.normalize()
        else:
            result["listing_date"] = pd.NaT
        for column, default in {
            "free_float_shares": np.nan,
            "is_fo_eligible": False,
            "upper_circuit_hit": False,
            "lower_circuit_hit": False,
        }.items():
            if column not in result.columns:
                result[column] = default
        result = result.sort_values(["symbol", "date"]).reset_index(drop=True)
        result["asset_return"] = result.groupby("symbol")["adj_close"].pct_change().fillna(0.0)
        result["log_return"] = (
            np.log(result["adj_close"])
            .groupby(result["symbol"])
            .diff()
            .replace([np.inf, -np.inf], np.nan)
        )
        inferred_listing_date = result.groupby("symbol")["date"].transform("min")
        result["listing_date"] = result["listing_date"].fillna(inferred_listing_date)
        return result

    def _run_reviews(self, review_schedule: list[ReviewDefinition], market_data: pd.DataFrame) -> pd.DataFrame:
        outputs: list[pd.DataFrame] = []
        for review in review_schedule:
            universe = self.universe_provider.get_universe(review.review_date.date()).copy()
            if universe.empty:
                continue
            symbols = sorted(universe["symbol"].astype(str).unique().tolist())
            fundamentals = self.fundamentals_provider.get_fundamentals(review.review_date.date(), symbols)
            review_frame = self._build_review_frame(review, market_data, symbols, fundamentals)
            if not review_frame.empty:
                outputs.append(review_frame)
        if not outputs:
            return pd.DataFrame()
        return pd.concat(outputs, ignore_index=True)

    def _build_review_frame(
        self,
        review: ReviewDefinition,
        market_data: pd.DataFrame,
        symbols: list[str],
        fundamentals: pd.DataFrame,
    ) -> pd.DataFrame:
        price_window = market_data[
            (market_data["symbol"].isin(symbols)) & (market_data["date"] <= review.review_date)
        ].copy()
        if price_window.empty:
            return pd.DataFrame()

        metrics = [
            self._compute_symbol_metrics(symbol, history.sort_values("date").reset_index(drop=True))
            for symbol, history in price_window.groupby("symbol", sort=True)
        ]
        review_frame = pd.DataFrame(metrics)
        if review_frame.empty:
            return review_frame

        fundamentals = fundamentals.copy()
        if "free_float_shares" in fundamentals.columns:
            review_frame = review_frame.drop(columns=["free_float_shares"], errors="ignore")
        review_frame = review_frame.merge(fundamentals, on="symbol", how="left")
        review_frame["review_date"] = review.review_date
        review_frame["effective_date"] = review.effective_date
        if "free_float_shares" not in review_frame.columns:
            review_frame["free_float_shares"] = np.nan

        review_frame["listed_for_1y"] = (
            review.review_date - review_frame["listing_date"]
        ).dt.days >= self.config.listing_history_days
        review_frame["promoter_pledge_ok"] = review_frame["promoter_pledge_pct"].fillna(np.inf) <= self.config.promoter_pledge_limit
        review_frame["adt_percentile"] = review_frame["adt_6m"].rank(pct=True, method="average")
        review_frame["turnover_percentile"] = review_frame["turnover_ratio_6m"].rank(pct=True, method="average")
        review_frame["adt_ok"] = review_frame["adt_percentile"] > 0.10
        review_frame["turnover_ok"] = review_frame["turnover_percentile"] > 0.10
        review_frame["circuit_ok"] = review_frame["is_fo_eligible"].fillna(False) | (
            review_frame["circuit_hit_ratio_6m"].fillna(1.0) < self.config.circuit_hit_threshold
        )
        review_frame["eligible"] = (
            review_frame["listed_for_1y"]
            & review_frame["adt_ok"]
            & review_frame["turnover_ok"]
            & review_frame["promoter_pledge_ok"]
            & review_frame["circuit_ok"]
        )

        eligible = review_frame[review_frame["eligible"]].copy()
        if eligible.empty:
            return self._finalize_review_frame(review_frame)

        scored = self._score_factors(eligible)
        selected = self._select_constituents(scored)
        result = review_frame.merge(
            scored[
                [
                    "symbol",
                    "momentum_score",
                    "quality_score",
                    "value_score",
                    "low_vol_score",
                    "momentum_rank",
                    "quality_rank",
                    "value_rank",
                    "low_vol_rank",
                    "composite_score",
                    "candidate_flag",
                ]
            ],
            on="symbol",
            how="left",
        )
        result = result.merge(
            selected[["symbol", "selection_rank", "selected_flag", "target_weight_equal", "target_weight_score"]],
            on="symbol",
            how="left",
        )
        return self._finalize_review_frame(result)

    def _finalize_review_frame(self, review_frame: pd.DataFrame) -> pd.DataFrame:
        result = review_frame.copy()
        for column in ["candidate_flag", "selected_flag"]:
            if column not in result.columns:
                result[column] = False
            result[column] = result[column].astype("boolean").fillna(False).astype(bool)
        for column in [
            "momentum_score",
            "quality_score",
            "value_score",
            "low_vol_score",
            "composite_score",
            "target_weight_equal",
            "target_weight_score",
        ]:
            if column not in result.columns:
                result[column] = 0.0
            result[column] = result[column].fillna(0.0)
        if "selection_rank" not in result.columns:
            result["selection_rank"] = np.nan
        return result.sort_values(
            ["selected_flag", "composite_score", "adt_6m", "symbol"],
            ascending=[False, False, False, True],
        ).reset_index(drop=True)

    def _compute_symbol_metrics(self, symbol: str, history: pd.DataFrame) -> dict[str, object]:
        short_window = history.tail(self.config.momentum_lookback_short_days)
        long_window = history.tail(self.config.momentum_lookback_long_days)
        liquidity_window = history.tail(self.config.liquidity_lookback_days).copy()
        liquidity_window["free_float_shares"] = liquidity_window["free_float_shares"].ffill().bfill()
        turnover = liquidity_window["volume"] / liquidity_window["free_float_shares"]
        circuit_hits = liquidity_window["upper_circuit_hit"].fillna(False) | liquidity_window["lower_circuit_hit"].fillna(False)
        short_vol = self._window_volatility(short_window)
        long_vol = self._window_volatility(long_window)
        one_year_vol = self._window_volatility(long_window)
        return {
            "symbol": symbol,
            "listing_date": history["listing_date"].min(),
            "adt_6m": float(liquidity_window["traded_value"].mean()) if not liquidity_window.empty else np.nan,
            "turnover_ratio_6m": float(turnover.replace([np.inf, -np.inf], np.nan).mean()) if not liquidity_window.empty else np.nan,
            "circuit_hit_ratio_6m": float(circuit_hits.mean()) if not liquidity_window.empty else np.nan,
            "is_fo_eligible": bool(history["is_fo_eligible"].dropna().iloc[-1]) if history["is_fo_eligible"].notna().any() else False,
            "momentum_6m_raw": self._window_return(short_window) / short_vol if pd.notna(short_vol) and short_vol > 0 else np.nan,
            "momentum_12m_raw": self._window_return(long_window) / long_vol if pd.notna(long_vol) and long_vol > 0 else np.nan,
            "low_vol_raw": (1.0 / one_year_vol) if pd.notna(one_year_vol) and one_year_vol > 0 else np.nan,
            "free_float_shares": liquidity_window["free_float_shares"].dropna().iloc[-1] if liquidity_window["free_float_shares"].notna().any() else np.nan,
        }

    def _score_factors(self, eligible: pd.DataFrame) -> pd.DataFrame:
        scored = eligible.copy()
        scored["momentum_score"] = self._percentile_rank(
            scored[["momentum_6m_raw", "momentum_12m_raw"]].mean(axis=1),
            higher_is_better=True,
        )
        quality_subscores = pd.DataFrame(
            {
                "roe": self._percentile_rank(scored["roe"], higher_is_better=True),
                "debt": self._percentile_rank(scored["debt_to_equity"], higher_is_better=False),
                "eps_var": self._percentile_rank(scored["eps_growth_variability_5y"], higher_is_better=False),
            }
        )
        scored["quality_score"] = self._percentile_rank(quality_subscores.mean(axis=1), higher_is_better=True)
        value_subscores = pd.DataFrame(
            {
                "earnings_yield": self._percentile_rank(scored["earnings_yield"], higher_is_better=True),
                "book_to_price": self._percentile_rank(scored["book_to_price"], higher_is_better=True),
                "sales_to_price": self._percentile_rank(scored["sales_to_price"], higher_is_better=True),
                "dividend_yield": self._percentile_rank(scored["dividend_yield"], higher_is_better=True),
            }
        )
        scored["value_score"] = self._percentile_rank(value_subscores.mean(axis=1), higher_is_better=True)
        scored["low_vol_score"] = self._percentile_rank(scored["low_vol_raw"], higher_is_better=True)

        factor_columns = ["momentum_score", "quality_score", "value_score", "low_vol_score"]
        for column in factor_columns:
            scored[column.replace("_score", "_rank")] = self._rank_for_selection(scored, column)

        candidate_symbols: set[str] = set()
        for column in factor_columns:
            candidate_symbols.update(self._top_n_symbols(scored, column, self.config.candidate_count_per_factor))
        scored["candidate_flag"] = scored["symbol"].isin(candidate_symbols)
        scored["composite_score"] = scored[factor_columns].mean(axis=1)
        return scored

    def _select_constituents(self, scored: pd.DataFrame) -> pd.DataFrame:
        candidates = scored[scored["candidate_flag"]].copy()
        if candidates.empty:
            candidates = scored.copy()
        selected = candidates.sort_values(
            ["composite_score", "adt_6m", "symbol"],
            ascending=[False, False, True],
        ).head(self.config.selection_count).copy()
        selected["selection_rank"] = np.arange(1, len(selected) + 1)
        selected["selected_flag"] = True
        selected["target_weight_equal"] = 1.0 / len(selected) if len(selected) else 0.0
        score_sum = float(selected["composite_score"].sum())
        if score_sum > 0:
            selected["target_weight_score"] = selected["composite_score"] / score_sum
        else:
            selected["target_weight_score"] = 1.0 / len(selected) if len(selected) else 0.0
        return selected

    def _build_constituent_weights(self, review_data: pd.DataFrame, trading_days: pd.DatetimeIndex) -> pd.DataFrame:
        if review_data.empty:
            return pd.DataFrame(columns=["date", "symbol", "weight_mode", "weight"])
        selected_reviews = review_data[review_data["selected_flag"]].sort_values(
            ["effective_date", "selection_rank", "symbol"]
        )
        outputs = [self._build_weights_for_mode(selected_reviews, trading_days, mode) for mode in self.config.weight_modes]
        return pd.concat(outputs, ignore_index=True)

    def _build_weights_for_mode(
        self,
        selected_reviews: pd.DataFrame,
        trading_days: pd.DatetimeIndex,
        weight_mode: WeightMode,
    ) -> pd.DataFrame:
        weight_column = "target_weight_equal" if weight_mode == WeightMode.EQUAL else "target_weight_score"
        review_groups = list(selected_reviews.groupby(["review_date", "effective_date"], sort=True))
        trading_day_positions = {day: idx for idx, day in enumerate(trading_days)}
        assignments: dict[pd.Timestamp, tuple[dict[str, float], pd.Timestamp | pd.NaT, pd.Timestamp | pd.NaT, int]] = {}
        current_weights: dict[str, float] = {}
        current_review: pd.Timestamp | pd.NaT = pd.NaT
        current_effective: pd.Timestamp | pd.NaT = pd.NaT
        cursor = 0

        for (review_date, effective_date), rows in review_groups:
            if effective_date not in trading_day_positions:
                continue
            effective_idx = trading_day_positions[effective_date]
            while cursor < effective_idx:
                day = trading_days[cursor]
                assignments[day] = (current_weights.copy(), current_review, current_effective, 0)
                cursor += 1
            target_weights = {row["symbol"]: float(row[weight_column]) for _, row in rows.iterrows()}
            roll_end = min(effective_idx + self.config.roll_days, len(trading_days))
            for roll_step, day_idx in enumerate(range(effective_idx, roll_end), start=1):
                alpha = roll_step / self.config.roll_days
                day = trading_days[day_idx]
                assignments[day] = (
                    self._blend_weights(current_weights, target_weights, alpha),
                    review_date,
                    effective_date,
                    roll_step,
                )
            cursor = roll_end
            current_weights = target_weights
            current_review = review_date
            current_effective = effective_date

        while cursor < len(trading_days):
            day = trading_days[cursor]
            assignments[day] = (current_weights.copy(), current_review, current_effective, 0)
            cursor += 1

        records: list[dict[str, object]] = []
        for day in trading_days:
            weights, review_date, effective_date, roll_day = assignments[day]
            for symbol, weight in weights.items():
                if abs(weight) < 1e-12:
                    continue
                records.append(
                    {
                        "date": day,
                        "symbol": symbol,
                        "weight_mode": weight_mode.value,
                        "weight": weight,
                        "review_date": review_date,
                        "effective_date": effective_date,
                        "roll_day": roll_day,
                    }
                )
        return pd.DataFrame(records)

    def _build_index_levels(
        self,
        constituent_weights: pd.DataFrame,
        market_data: pd.DataFrame,
        trading_days: pd.DatetimeIndex,
    ) -> pd.DataFrame:
        return_matrix = (
            market_data.pivot(index="date", columns="symbol", values="asset_return")
            .reindex(trading_days)
            .fillna(0.0)
        )
        outputs: list[pd.DataFrame] = []
        for weight_mode in self.config.weight_modes:
            frame = constituent_weights[constituent_weights["weight_mode"] == weight_mode.value].copy()
            if frame.empty:
                outputs.append(
                    pd.DataFrame(
                        {
                            "date": trading_days,
                            "weight_mode": weight_mode.value,
                            "daily_return": 0.0,
                            "index_level": self.config.base_level,
                        }
                    )
                )
                continue
            weights_by_day = {day: group.set_index("symbol")["weight"].to_dict() for day, group in frame.groupby("date")}
            level = self.config.base_level
            records: list[dict[str, object]] = []
            for idx, day in enumerate(trading_days):
                if idx == 0:
                    daily_return = 0.0
                else:
                    weights = weights_by_day.get(day, {})
                    daily_return = float(sum(weight * return_matrix.at[day, symbol] for symbol, weight in weights.items())) if weights else 0.0
                    level *= 1.0 + daily_return
                records.append(
                    {
                        "date": day,
                        "weight_mode": weight_mode.value,
                        "daily_return": daily_return,
                        "index_level": level,
                    }
                )
            outputs.append(pd.DataFrame(records))
        return pd.concat(outputs, ignore_index=True)

    @staticmethod
    def _window_return(history: pd.DataFrame) -> float:
        if len(history) < 2:
            return np.nan
        start = float(history["adj_close"].iloc[0])
        end = float(history["adj_close"].iloc[-1])
        return (end / start) - 1.0 if start > 0 else np.nan

    def _window_volatility(self, history: pd.DataFrame) -> float:
        log_returns = history["log_return"].dropna()
        if len(log_returns) < 2:
            return np.nan
        return float(log_returns.std(ddof=1) * np.sqrt(self.config.trading_days_per_year))

    @staticmethod
    def _percentile_rank(series: pd.Series, higher_is_better: bool) -> pd.Series:
        return series.rank(method="average", pct=True, ascending=higher_is_better)

    @staticmethod
    def _blend_weights(old_weights: dict[str, float], new_weights: dict[str, float], alpha: float) -> dict[str, float]:
        symbols = set(old_weights) | set(new_weights)
        return {
            symbol: ((1.0 - alpha) * old_weights.get(symbol, 0.0)) + (alpha * new_weights.get(symbol, 0.0))
            for symbol in symbols
        }

    def _top_n_symbols(self, frame: pd.DataFrame, score_column: str, count: int) -> list[str]:
        ordered = frame.sort_values([score_column, "adt_6m", "symbol"], ascending=[False, False, True])
        return ordered.head(min(count, len(ordered)))["symbol"].tolist()

    def _rank_for_selection(self, frame: pd.DataFrame, score_column: str) -> pd.Series:
        ordered = frame.sort_values([score_column, "adt_6m", "symbol"], ascending=[False, False, True]).reset_index()
        ordered["selection_rank"] = np.arange(1, len(ordered) + 1)
        return ordered.set_index("index")["selection_rank"].reindex(frame.index)
