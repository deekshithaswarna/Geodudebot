"""Tests for daily meal total aggregation."""
import pytest
import pytest_asyncio
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import MealLog
from db.queries import get_daily_meal_totals
from utils import today_london


@pytest.mark.asyncio
async def test_totals_empty(session: AsyncSession, user):
    totals = await get_daily_meal_totals(session, user.telegram_id)
    assert totals["calories"] == 0
    assert totals["protein_g"] == 0.0


@pytest.mark.asyncio
async def test_totals_single_meal(session: AsyncSession, user):
    session.add(MealLog(
        user_id=user.id,
        meal_type="lunch",
        logged_at=datetime.utcnow(),
        calories=500,
        protein_g=40.0,
        carbs_g=50.0,
        fat_g=12.0,
    ))
    await session.commit()

    totals = await get_daily_meal_totals(session, user.telegram_id)
    assert totals["calories"] == 500
    assert totals["protein_g"] == pytest.approx(40.0)
    assert totals["carbs_g"] == pytest.approx(50.0)
    assert totals["fat_g"] == pytest.approx(12.0)


@pytest.mark.asyncio
async def test_totals_multiple_meals(session: AsyncSession, user):
    for cal, pro in ((400, 30), (600, 50), (300, 20)):
        session.add(MealLog(
            user_id=user.id,
            meal_type="other",
            logged_at=datetime.utcnow(),
            calories=cal,
            protein_g=pro,
            carbs_g=0.0,
            fat_g=0.0,
        ))
    await session.commit()

    totals = await get_daily_meal_totals(session, user.telegram_id)
    assert totals["calories"] == 1300
    assert totals["protein_g"] == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_totals_ignores_other_users(session: AsyncSession, user):
    from db.queries import get_or_create_user
    other = await get_or_create_user(session, telegram_id=11111)
    await session.commit()

    session.add(MealLog(
        user_id=other.id,
        meal_type="lunch",
        logged_at=datetime.utcnow(),
        calories=999,
        protein_g=99.0,
        carbs_g=0.0,
        fat_g=0.0,
    ))
    await session.commit()

    totals = await get_daily_meal_totals(session, user.telegram_id)
    assert totals["calories"] == 0


@pytest.mark.asyncio
async def test_totals_none_values_treated_as_zero(session: AsyncSession, user):
    session.add(MealLog(
        user_id=user.id,
        meal_type="snack",
        logged_at=datetime.utcnow(),
        calories=None,
        protein_g=None,
        carbs_g=None,
        fat_g=None,
    ))
    await session.commit()

    totals = await get_daily_meal_totals(session, user.telegram_id)
    assert totals["calories"] == 0
    assert totals["protein_g"] == 0.0
