"""Tests for EMA trend calculation."""
import pytest
from services.trend import compute_ema, current_trend, weekly_rate


def test_single_value():
    assert compute_ema([72.0]) == [72.0]


def test_ema_seeds_on_first_value():
    result = compute_ema([70.0, 72.0])
    # Second value: 0.25*72 + 0.75*70 = 18 + 52.5 = 70.5
    assert result[0] == 70.0
    assert result[1] == pytest.approx(70.5, abs=0.01)


def test_ema_trends_toward_new_stable_value():
    # Feed 100 days at 72.0 starting from 70.0 — should converge near 72.0
    weights = [70.0] + [72.0] * 30
    result = compute_ema(weights)
    assert result[-1] == pytest.approx(72.0, abs=0.1)


def test_ema_smooths_spike():
    base = [72.0] * 10
    spike = base + [80.0] + [72.0] * 5
    result = compute_ema(spike)
    # Trend should not exceed 74 after the spike
    assert result[11] < 74.0


def test_current_trend_empty():
    assert current_trend([]) is None


def test_current_trend_single():
    assert current_trend([65.5]) == 65.5


def test_weekly_rate_returns_none_below_7_points():
    assert weekly_rate([70.0] * 6) is None


def test_weekly_rate_flat():
    flat = [70.0] * 14
    rate = weekly_rate(flat)
    assert rate == pytest.approx(0.0, abs=0.01)


def test_weekly_rate_steady_loss():
    # Losing exactly 0.3 kg/week = 0.3/7 kg/day
    daily_loss = 0.3 / 7
    weights = [70.0 - i * daily_loss for i in range(14)]
    rate = weekly_rate(weights)
    assert rate == pytest.approx(-0.3, abs=0.02)


def test_ema_alpha_bounds():
    weights = [i * 1.0 for i in range(20)]
    result = compute_ema(weights, alpha=0.25)
    assert len(result) == 20
    # Values must be monotonically increasing
    assert all(result[i] <= result[i + 1] for i in range(len(result) - 1))
