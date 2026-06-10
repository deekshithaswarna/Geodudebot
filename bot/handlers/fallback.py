import logging
from telegram import Update
from telegram.ext import ContextTypes
from config import config

logger = logging.getLogger(__name__)


def is_allowed(update: Update) -> bool:
    user = update.effective_user
    return user is not None and user.id == config.allowed_user_id


async def handle_unauthorized(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user:
        logger.warning("Rejected message from user %d", update.effective_user.id)
    if update.message:
        await update.message.reply_text("This bot is private.")


async def handle_unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Unknown command. Try /goals, /weightchart, or /settings."
    )


async def handle_unexpected_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    pass
