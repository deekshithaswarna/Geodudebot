"""Server-side chart generation. Returns PNG bytes for Telegram photo messages."""
import io
from datetime import date, timedelta
from typing import Optional
import matplotlib
matplotlib.use("Agg")  # non-interactive backend — must be before pyplot import
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from sqlalchemy.ext.asyncio import AsyncSession
from db.queries import get_weight_history, get_active_goal
from services.trend import compute_ema


async def generate_weight_chart(
    session: AsyncSession, telegram_id: int
) -> Optional[bytes]:
    logs = await get_weight_history(session, telegram_id, days=90)
    if not logs:
        return None

    goal = await get_active_goal(session, telegram_id)

    dates = [l.logged_at.date() for l in logs]
    raw_weights = [l.weight_kg for l in logs]
    trends = compute_ema(raw_weights)

    fig, ax = plt.subplots(figsize=(10, 5))
    fig.patch.set_facecolor("#f9f9f9")
    ax.set_facecolor("#f9f9f9")

    ax.scatter(dates, raw_weights, s=18, alpha=0.5, color="#888888", zorder=3, label="Daily weight")
    ax.plot(dates, trends, linewidth=2.0, color="#2563eb", label="7-day trend", zorder=4)

    if goal:
        start_date = dates[0]
        start_trend = trends[0]
        rate_per_day = goal.weight_change_rate / 7.0
        end_date = max(dates) + timedelta(days=14)
        target_dates = [start_date, end_date]
        target_weights = [
            start_trend + rate_per_day * (d - start_date).days
            for d in target_dates
        ]
        ax.plot(
            target_dates, target_weights,
            linestyle="--", color="#9ca3af", linewidth=1.2,
            label=f"Target ({goal.weight_change_rate:+.1f} kg/wk)",
            zorder=2,
        )

    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=0, interval=1))
    plt.xticks(rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("Weight (kg)", fontsize=9)
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.25, linestyle="--")
    ax.spines[["top", "right"]].set_visible(False)

    if trends:
        current = trends[-1]
        ax.set_title(f"Trend: {current:.1f} kg", fontsize=10, pad=8)

    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()
