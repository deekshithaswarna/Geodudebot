"""
Deterministic nutrition calculations — totals, adherence, weekly budget.
No LLM calls here.
"""
from datetime import date, timedelta
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from db.queries import get_daily_meal_totals, get_active_goal


async def daily_remaining(
    session: AsyncSession, telegram_id: int, for_date: Optional[date] = None
) -> dict:
    """
    Return remaining calories/protein vs today's targets.
    Also includes totals and goal targets.
    """
    goal = await get_active_goal(session, telegram_id)
    totals = await get_daily_meal_totals(session, telegram_id, for_date)

    if goal is None:
        return {"has_goal": False, **totals}

    return {
        "has_goal": True,
        "calories_logged": totals["calories"],
        "calories_target": goal.calories_daily,
        "calories_remaining": goal.calories_daily - totals["calories"],
        "protein_logged": totals["protein_g"],
        "protein_target": goal.protein_g,
        "protein_remaining": goal.protein_g - totals["protein_g"],
        "carbs_logged": totals["carbs_g"],
        "carbs_target": goal.carbs_g,
        "fat_logged": totals["fat_g"],
        "fat_target": goal.fat_g,
    }


def format_running_totals(remaining: dict) -> str:
    if not remaining.get("has_goal"):
        return ""
    cal_logged = remaining["calories_logged"]
    cal_target = remaining["calories_target"]
    cal_rem = remaining["calories_remaining"]
    pro_logged = remaining["protein_logged"]
    pro_target = remaining["protein_target"]
    pro_rem = remaining["protein_remaining"]
    return (
        f"Today: {cal_logged}/{cal_target} kcal  ·  {pro_logged:.0f}/{pro_target}g protein\n"
        f"{cal_rem} kcal and {pro_rem:.0f}g protein remaining."
    )


def adherence_pct(logged: float, target: float) -> float:
    if target == 0:
        return 100.0
    return min(round(logged / target * 100, 1), 200.0)


async def weekly_totals(
    session: AsyncSession, telegram_id: int, week_start: date
) -> dict:
    """Sum totals across a Mon–Sun week for the weekly review."""
    from db.queries import get_daily_meal_totals

    totals = {"calories": 0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
    for i in range(7):
        day_totals = await get_daily_meal_totals(
            session, telegram_id, week_start + timedelta(days=i)
        )
        for k in totals:
            totals[k] += day_totals[k]
    return totals
