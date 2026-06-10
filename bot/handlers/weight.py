"""
Weigh-in handler.
Responds to numeric messages when the bot is awaiting a weigh-in reply.
"""
import logging
from telegram import Update
from telegram.ext import ContextTypes
from db.session import get_session
from db.queries import (
    log_weight, get_weight_history, get_active_goal, get_previous_trend,
)
from services.trend import compute_ema, weekly_rate
from utils import parse_weight, format_trend_delta

logger = logging.getLogger(__name__)

_AWAITING = "awaiting_weigh_in"


async def handle_weight_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    text = update.message.text.strip()
    val = parse_weight(text)

    # Only process if awaiting OR if user explicitly sent a value
    awaiting = context.user_data.get(_AWAITING, False)
    if not awaiting and val is None:
        return

    if val is None:
        if awaiting:
            await update.message.reply_text(
                "That doesn't look like a weight. Send a number in kg (e.g. 72.4), "
                "or type 'skip'."
            )
        return

    if text.lower() == "skip":
        context.user_data[_AWAITING] = False
        await update.message.reply_text("Weigh-in skipped for today.")
        return

    user_id = update.effective_user.id

    async with get_session() as session:
        history = await get_weight_history(session, user_id, days=30)
        weights = [l.weight_kg for l in history] + [val]
        ema_values = compute_ema(weights)
        trend = ema_values[-1]

        prev_trend = await get_previous_trend(session, user_id)
        await log_weight(session, user_id, val, source="manual", trend_kg=trend)
        goal = await get_active_goal(session, user_id)

    context.user_data[_AWAITING] = False

    delta_str = format_trend_delta(trend, prev_trend) if prev_trend else ""
    delta_part = f" ({delta_str} this week)" if delta_str else ""

    # Commentary based on trend vs target
    commentary = ""
    if goal and prev_trend:
        rate = weekly_rate([l.weight_kg for l in history[-7:]] + [val])
        if rate is not None:
            target = goal.weight_change_rate
            diff = rate - target
            if abs(diff) < 0.1:
                commentary = "On track for your target."
            elif diff < -0.15:
                commentary = (
                    "Trend is moving faster than target — this can be water weight. "
                    "I'll flag it if it continues."
                )
            elif diff > 0.15:
                commentary = "Trend is a bit behind target — let's see how the week goes."

    reply = f"Logged {val} kg. Trend: {trend:.1f} kg{delta_part}."
    if commentary:
        reply += f" {commentary}"

    await update.message.reply_text(reply)


async def handle_skip_weigh_in(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    context.user_data[_AWAITING] = False
    await update.message.reply_text("Weigh-in skipped for today.")
