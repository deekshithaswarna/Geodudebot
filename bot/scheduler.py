"""
All APScheduler jobs. Every job reads its time from the settings table so
reschedule_all_jobs() can be called whenever settings change.
"""
import logging
from datetime import time
import pytz
from telegram.ext import Application, ContextTypes
from config import config
from db.session import get_session
from db.queries import has_weight_log_today, get_setting

logger = logging.getLogger(__name__)
TZ = pytz.timezone("Europe/London")


# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------

def _time(hhmm: str) -> time:
    h, m = map(int, hhmm.split(":"))
    return time(h, m, tzinfo=TZ)


def _remove_job(app: Application, name: str) -> None:
    for job in app.job_queue.jobs():
        if job.name == name:
            job.schedule_removal()


# ---------------------------------------------------------------------------
# Job callbacks (Phase 1: weigh-in only; rest are stubs)
# ---------------------------------------------------------------------------

async def weigh_in_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = config.allowed_user_id
    async with get_session() as session:
        already_logged = await has_weight_log_today(session, user_id)

    if already_logged:
        return

    await context.bot.send_message(
        chat_id=user_id,
        text="Good morning! What did the scales say today? (kg)",
    )
    if user_id not in context.application.user_data:
        context.application.user_data[user_id] = {}
    context.application.user_data[user_id]["awaiting_weigh_in"] = True


async def breakfast_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 2


async def lunch_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 2


async def snack_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 2


async def dinner_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 2


async def steps_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 4


async def workout_prescription_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 3


async def workout_checkin_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 3


async def weekly_review_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 4


async def silence_check_job(context: ContextTypes.DEFAULT_TYPE) -> None:
    pass  # Phase 4


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

async def reschedule_all_jobs(app: Application) -> None:
    """Read times from settings DB and (re)register all cron jobs."""
    user_id = config.allowed_user_id
    jq = app.job_queue

    async with get_session() as session:
        weigh_in_time = await get_setting(session, user_id, "weigh_in_time", "07:30")

    # Remove existing jobs before re-adding (idempotent)
    for name in (
        "weigh_in", "breakfast", "lunch", "snack", "dinner",
        "steps", "workout_prescription", "workout_checkin",
        "weekly_review", "silence_check",
    ):
        _remove_job(app, name)

    jq.run_daily(weigh_in_job, time=_time(weigh_in_time), name="weigh_in")
    jq.run_daily(breakfast_job, time=_time("09:00"), name="breakfast")
    jq.run_daily(lunch_job, time=_time("12:30"), name="lunch")
    jq.run_daily(snack_job, time=_time("15:30"), name="snack")
    jq.run_daily(dinner_job, time=_time("19:00"), name="dinner")
    jq.run_daily(steps_job, time=_time("21:30"), name="steps")

    # Workout jobs — Tue(1), Thu(3), Sun(6) in APScheduler day-of-week numbering
    jq.run_custom(
        workout_prescription_job,
        job_kwargs={"trigger": "cron", "day_of_week": "tue,thu,sun",
                    "hour": 7, "minute": 35, "timezone": TZ},
        name="workout_prescription",
    )
    jq.run_custom(
        workout_checkin_job,
        job_kwargs={"trigger": "cron", "day_of_week": "tue,thu,sun",
                    "hour": 20, "minute": 30, "timezone": TZ},
        name="workout_checkin",
    )
    jq.run_custom(
        weekly_review_job,
        job_kwargs={"trigger": "cron", "day_of_week": "sun",
                    "hour": 19, "minute": 30, "timezone": TZ},
        name="weekly_review",
    )
    jq.run_daily(silence_check_job, time=_time("10:00"), name="silence_check")

    logger.info("All scheduled jobs registered (weigh-in at %s)", weigh_in_time)
