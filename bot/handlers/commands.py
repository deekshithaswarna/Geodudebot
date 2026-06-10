"""
Simple one-shot commands: /start, /help, /weightchart.
"""
import logging
from telegram import Update
from telegram.ext import ContextTypes
from db.session import get_session
from db.queries import get_active_goal
from services.charts import generate_weight_chart

logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    async with get_session() as session:
        goal = await get_active_goal(session, update.effective_user.id)

    if goal:
        await update.message.reply_text(
            "Hey, welcome back. Your goals are already set up.\n\n"
            "Commands:\n"
            "  /goals — update targets\n"
            "  /weightchart — weight trend chart\n"
            "  /settings — configure schedules\n"
            "  /help — this list"
        )
    else:
        await update.message.reply_text(
            "Welcome to Geodude — your personal fitness and nutrition coach.\n\n"
            "Let's get started. Type /goals to set up your targets."
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Commands:\n"
        "  /goals — set up or update targets\n"
        "  /weightchart — weight trend chart\n"
        "  /settings — configure prompt times\n"
        "  /help — this list\n\n"
        "Phase 2 (coming soon): meal logging\n"
        "Phase 3 (coming soon): workout tracking"
    )


async def weight_chart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("Generating your weight chart...")
    async with get_session() as session:
        chart_bytes = await generate_weight_chart(session, update.effective_user.id)

    if chart_bytes is None:
        await update.message.reply_text(
            "No weight data yet. Log your first weigh-in and try again."
        )
        return

    await update.message.reply_photo(photo=chart_bytes, caption="Weight trend — last 90 days")


async def settings_stub(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Settings customisation arrives in Phase 5.\n\n"
        "Current defaults:\n"
        "  Weigh-in:       07:30\n"
        "  Breakfast:      09:00\n"
        "  Lunch:          12:30\n"
        "  Snack:          15:30\n"
        "  Dinner:         19:00\n"
        "  Steps:          21:30\n"
        "  Weekly review:  Sunday 19:30\n"
        "  Workout days:   Tue / Thu / Sun"
    )
