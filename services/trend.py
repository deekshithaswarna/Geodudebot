"""
Exponential moving average for weight trend.
All logic is deterministic — no LLM involved.
"""
from __future__ import annotations


def compute_ema(weights: list[float], alpha: float = 0.25) -> list[float]:
    """
    EMA with α=0.25 (equivalent to an 8-period EMA, emphasising recent values).
    First weight seeds the EMA.
    """
    if not weights:
        return []
    result = [weights[0]]
    for w in weights[1:]:
        result.append(alpha * w + (1.0 - alpha) * result[-1])
    return [round(v, 2) for v in result]


def current_trend(weights: list[float]) -> float | None:
    if not weights:
        return None
    return compute_ema(weights)[-1]


def weekly_rate(trend_values: list[float], days_per_entry: float = 1.0) -> float | None:
    """
    Estimate kg/week from a series of trend values (assumed one per day).
    Uses linear regression slope × 7 over the supplied values.
    Returns None if fewer than 7 data points.
    """
    if len(trend_values) < 7:
        return None
    n = len(trend_values)
    x_mean = (n - 1) / 2
    y_mean = sum(trend_values) / n
    numerator = sum((i - x_mean) * (y - y_mean) for i, y in enumerate(trend_values))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    if denominator == 0:
        return None
    slope_per_day = numerator / denominator
    return round(slope_per_day * 7, 3)
