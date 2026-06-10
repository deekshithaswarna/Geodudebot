"""All database access lives here. Handlers and services never import models directly."""
import json
from datetime import datetime, date, timedelta
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from db.models import (
    User, Goal, WeightLog, MealLog, Setting, Exercise, ProgrammeEntry,
    GoalHistory,
)
from utils import today_london, now_london


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

async def get_user(session: AsyncSession, telegram_id: int) -> Optional[User]:
    result = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    return result.scalar_one_or_none()


async def get_or_create_user(session: AsyncSession, telegram_id: int) -> User:
    user = await get_user(session, telegram_id)
    if user is None:
        user = User(telegram_id=telegram_id)
        session.add(user)
        await session.flush()
    return user


async def update_user_profile(
    session: AsyncSession,
    telegram_id: int,
    height_cm: Optional[float] = None,
    age: Optional[int] = None,
    biological_sex: Optional[str] = None,
) -> None:
    user = await get_or_create_user(session, telegram_id)
    if height_cm is not None:
        user.height_cm = height_cm
    if age is not None:
        user.age = age
    if biological_sex is not None:
        user.biological_sex = biological_sex


# ---------------------------------------------------------------------------
# Goals
# ---------------------------------------------------------------------------

async def get_active_goal(session: AsyncSession, telegram_id: int) -> Optional[Goal]:
    user = await get_user(session, telegram_id)
    if not user:
        return None
    result = await session.execute(
        select(Goal)
        .where(and_(Goal.user_id == user.id, Goal.is_active == True))
        .order_by(Goal.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def save_goal(
    session: AsyncSession,
    telegram_id: int,
    calories: int,
    protein_g: int,
    carbs_g: int,
    fat_g: int,
    workouts_per_week: int,
    steps_daily: int,
    weight_change_rate: float,
) -> Goal:
    user = await get_or_create_user(session, telegram_id)

    # Deactivate old goals
    old = await get_active_goal(session, telegram_id)
    if old:
        old_data = {
            "calories_daily": old.calories_daily,
            "protein_g": old.protein_g,
            "carbs_g": old.carbs_g,
            "fat_g": old.fat_g,
            "weight_change_rate": old.weight_change_rate,
        }
        history = GoalHistory(
            user_id=user.id,
            goals_json=json.dumps(old_data),
            reason="replaced by new goal setup",
        )
        session.add(history)
        old.is_active = False

    goal = Goal(
        user_id=user.id,
        calories_daily=calories,
        protein_g=protein_g,
        carbs_g=carbs_g,
        fat_g=fat_g,
        workouts_per_week=workouts_per_week,
        steps_daily=steps_daily,
        weight_change_rate=weight_change_rate,
        effective_from=today_london(),
    )
    session.add(goal)
    await session.flush()
    return goal


# ---------------------------------------------------------------------------
# Programme
# ---------------------------------------------------------------------------

async def save_programme(
    session: AsyncSession,
    telegram_id: int,
    upper_exercises: list[str],
    lower_exercises: list[str],
    lower_alternates_pair: Optional[tuple[str, str]] = None,
) -> None:
    """Save or replace the user's exercise programme."""
    user = await get_or_create_user(session, telegram_id)

    # Deactivate existing programme entries
    result = await session.execute(
        select(ProgrammeEntry).where(ProgrammeEntry.user_id == user.id)
    )
    for entry in result.scalars().all():
        entry.is_active = False

    def _default_weight(name: str) -> float:
        name_lower = name.lower()
        if any(x in name_lower for x in ("press", "squat", "deadlift", "row", "thrust")):
            return 40.0
        if any(x in name_lower for x in ("lat", "cable", "machine", "leg press")):
            return 40.0
        return 10.0

    alternate_names = set()
    if lower_alternates_pair:
        alternate_names = {lower_alternates_pair[0].lower(), lower_alternates_pair[1].lower()}

    for workout_type, names in (("upper", upper_exercises), ("lower", lower_exercises)):
        for i, name in enumerate(names):
            result = await session.execute(
                select(Exercise).where(
                    and_(Exercise.user_id == user.id, Exercise.name == name)
                )
            )
            ex = result.scalar_one_or_none()
            if ex is None:
                ex = Exercise(user_id=user.id, name=name, category=workout_type)
                session.add(ex)
                await session.flush()

            entry = ProgrammeEntry(
                user_id=user.id,
                workout_type=workout_type,
                exercise_id=ex.id,
                sort_order=i,
                starting_weight_kg=_default_weight(name),
                lower_alternates=(name.lower() in alternate_names),
            )
            session.add(entry)


# ---------------------------------------------------------------------------
# Weight logs
# ---------------------------------------------------------------------------

async def has_weight_log_today(session: AsyncSession, telegram_id: int) -> bool:
    user = await get_user(session, telegram_id)
    if not user:
        return False
    today = today_london()
    result = await session.execute(
        select(func.count(WeightLog.id)).where(
            and_(
                WeightLog.user_id == user.id,
                func.date(WeightLog.logged_at) == today,
            )
        )
    )
    return (result.scalar() or 0) > 0


async def log_weight(
    session: AsyncSession,
    telegram_id: int,
    weight_kg: float,
    source: str = "manual",
    trend_kg: Optional[float] = None,
) -> WeightLog:
    user = await get_or_create_user(session, telegram_id)
    entry = WeightLog(
        user_id=user.id,
        logged_at=now_london(),
        weight_kg=weight_kg,
        source=source,
        trend_kg=trend_kg,
    )
    session.add(entry)
    await session.flush()
    return entry


async def get_weight_history(
    session: AsyncSession, telegram_id: int, days: int = 90
) -> list[WeightLog]:
    user = await get_user(session, telegram_id)
    if not user:
        return []
    cutoff = today_london() - timedelta(days=days)
    result = await session.execute(
        select(WeightLog)
        .where(
            and_(
                WeightLog.user_id == user.id,
                func.date(WeightLog.logged_at) >= cutoff,
            )
        )
        .order_by(WeightLog.logged_at.asc())
    )
    return list(result.scalars().all())


async def get_previous_trend(session: AsyncSession, telegram_id: int) -> Optional[float]:
    """Return the most recent stored trend_kg before today."""
    user = await get_user(session, telegram_id)
    if not user:
        return None
    today = today_london()
    result = await session.execute(
        select(WeightLog.trend_kg)
        .where(
            and_(
                WeightLog.user_id == user.id,
                WeightLog.trend_kg.isnot(None),
                func.date(WeightLog.logged_at) < today,
            )
        )
        .order_by(WeightLog.logged_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


# ---------------------------------------------------------------------------
# Meal logs
# ---------------------------------------------------------------------------

async def get_daily_meal_totals(
    session: AsyncSession, telegram_id: int, for_date: Optional[date] = None
) -> dict:
    """Return summed calories/protein/carbs/fat for a given date (defaults today)."""
    user = await get_user(session, telegram_id)
    if not user:
        return {"calories": 0, "protein_g": 0.0, "carbs_g": 0.0, "fat_g": 0.0}
    if for_date is None:
        for_date = today_london()
    result = await session.execute(
        select(
            func.coalesce(func.sum(MealLog.calories), 0),
            func.coalesce(func.sum(MealLog.protein_g), 0.0),
            func.coalesce(func.sum(MealLog.carbs_g), 0.0),
            func.coalesce(func.sum(MealLog.fat_g), 0.0),
        ).where(
            and_(
                MealLog.user_id == user.id,
                func.date(MealLog.logged_at) == for_date,
            )
        )
    )
    row = result.one()
    return {
        "calories": int(row[0]),
        "protein_g": float(row[1]),
        "carbs_g": float(row[2]),
        "fat_g": float(row[3]),
    }


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

async def get_setting(
    session: AsyncSession, telegram_id: int, key: str, default: Optional[str] = None
) -> Optional[str]:
    user = await get_user(session, telegram_id)
    if not user:
        return default
    result = await session.execute(
        select(Setting.value).where(
            and_(Setting.user_id == user.id, Setting.key == key)
        )
    )
    val = result.scalar_one_or_none()
    return val if val is not None else default


async def set_setting(
    session: AsyncSession, telegram_id: int, key: str, value: str
) -> None:
    user = await get_or_create_user(session, telegram_id)
    result = await session.execute(
        select(Setting).where(
            and_(Setting.user_id == user.id, Setting.key == key)
        )
    )
    setting = result.scalar_one_or_none()
    if setting:
        setting.value = value
        setting.updated_at = now_london()
    else:
        session.add(Setting(user_id=user.id, key=key, value=value))
