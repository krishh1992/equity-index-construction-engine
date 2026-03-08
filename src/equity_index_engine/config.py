from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class WeightMode(StrEnum):
    EQUAL = "equal"
    MQVLV_SCORE = "mqvlv_score"


@dataclass(slots=True, frozen=True)
class MQVLvStrategyConfig:
    universe: str = "NIFTY500"
    selection_count: int = 10
    candidate_count_per_factor: int = 25
    start_date: date = date(2018, 1, 1)
    base_level: float = 1000.0
    review_lookback_buffer_days: int = 400
    review_business_day: int = 5
    roll_days: int = 3
    return_type: str = "price"
    weight_modes: tuple[WeightMode, ...] = (WeightMode.EQUAL, WeightMode.MQVLV_SCORE)
    liquidity_lookback_days: int = 126
    momentum_lookback_short_days: int = 126
    momentum_lookback_long_days: int = 252
    volatility_lookback_days: int = 252
    listing_history_days: int = 365
    promoter_pledge_limit: float = 0.20
    circuit_hit_threshold: float = 0.20
    trading_days_per_year: int = 252

    def __post_init__(self) -> None:
        if self.selection_count <= 0:
            raise ValueError("selection_count must be positive")
        if self.candidate_count_per_factor < self.selection_count:
            raise ValueError("candidate_count_per_factor must be >= selection_count")
        if self.review_business_day <= 0:
            raise ValueError("review_business_day must be positive")
        if self.roll_days <= 0:
            raise ValueError("roll_days must be positive")
        if self.base_level <= 0:
            raise ValueError("base_level must be positive")
        if self.return_type != "price":
            raise ValueError("Only price-return indexes are supported in v1")
