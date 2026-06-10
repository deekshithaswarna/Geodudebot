"""
Entry point. Runs PTB bot (polling) alongside the aiohttp health-export server.
"""
import asyncio
import logging
import os
import signal
from pathlib import Path

from aiohttp import web
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    PicklePersistence,
    filters,
)

from config import config
from db.session import init_db
from bot.handlers.commands import start, help_command, weight_chart, settings_stub
from bot.handlers.goals import build_goals_handler
from bot.handlers.weight import handle_weight_message
from bot.handlers.fallback import (
    handle_unauthorized,
    handle_unknown_command,
    is_allowed,
)
from bot.scheduler import reschedule_all_jobs
from webhook.health_export import build_health_app

logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    level=getattr(logging, config.log_level.upper(), logging.INFO),
)
logger = logging.getLogger(__name__)


def _build_application() -> Application:
    Path(config.persistence_file).parent.mkdir(parents=True, exist_ok=True)
    Path(config.photos_dir).mkdir(parents=True, exist_ok=True)

    persistence = PicklePersistence(filepath=config.persistence_file)
    auth_filter = filters.User(user_id=config.allowed_user_id)

    app = (
        Application.builder()
        .token(config.telegram_token)
        .persistence(persistence)
        .build()
    )

    # /goals conversation (priority group 0)
    app.add_handler(build_goals_handler(auth_filter))

    # Commands
    app.add_handler(CommandHandler("start", start, filters=auth_filter))
    app.add_handler(CommandHandler("help", help_command, filters=auth_filter))
    app.add_handler(CommandHandler("weightchart", weight_chart, filters=auth_filter))
    app.add_handler(CommandHandler("settings", settings_stub, filters=auth_filter))

    # Numeric text → weigh-in handler (when awaiting)
    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & auth_filter,
            handle_weight_message,
        )
    )

    # Catch unauthorized users
    app.add_handler(
        MessageHandler(~auth_filter, handle_unauthorized)
    )

    # Unknown commands
    app.add_handler(
        MessageHandler(filters.COMMAND & auth_filter, handle_unknown_command)
    )

    return app


async def _run() -> None:
    await init_db()
    logger.info("Database initialised")

    app = _build_application()

    health_app = build_health_app()
    health_runner = web.AppRunner(health_app)
    await health_runner.setup()
    health_site = web.TCPSite(health_runner, "0.0.0.0", config.health_webhook_port)

    stop_event = asyncio.Event()

    def _handle_signal() -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _handle_signal)

    async with app:
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        await health_site.start()
        await reschedule_all_jobs(app)

        logger.info(
            "Bot running (polling). Health webhook on port %d.",
            config.health_webhook_port,
        )

        await stop_event.wait()

        logger.info("Shutting down...")
        await app.updater.stop()
        await app.stop()

    await health_runner.cleanup()
    logger.info("Shutdown complete.")


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
