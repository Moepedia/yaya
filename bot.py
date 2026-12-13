"""Telegram Bot Entry Point"""
import asyncio
import logging
import random
import re
import os
import signal
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Optional

from telegram import BotCommand
from telegram.error import NetworkError
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    PreCheckoutQueryHandler,
    filters,
)
from telegram.request import HTTPXRequest

from config import ADMIN_USER_ID, BOT_TOKEN
from database_mysql import Database
from handlers.user_commands import (
    start_command,
    about_command,
    help_command,
    balance_command,
    checkin_command,
    invite_command,
    use_command,
    history_command,
)
from handlers.verify_commands import (
    verify_command,
    verify2_command,
    verify3_command,
    verify4_command,
    verify5_command,
    verify6_command,
    getV4Code_command,
    check_command,
)
from handlers.manual_email_commands import (
    verify7_command,
)
from handlers.menu_commands import (
    menu_callback,
    menu_command,
    text_input_router,
)
from handlers.admin_commands import (
    addbalance_command,
    block_command,
    white_command,
    blacklist_command,
    genkey_command,
    listkeys_command,
    broadcast_command,
    programs_command,
    setprogram_command,
    resetprogram_command,
    cleanhistory_command,
    health_command,
)
from handlers.payment_commands import (
    buy_command,
    orders_command,
    precheckout_callback,
    successful_payment_handler,
    confirmorder_command,
    cancelorder_command,
    refundorder_command,
    paystats_command,
    setpackages_command,
    resetpackages_command,
)
from utils import platforms
from utils.captcha_solver import reset_solver_cache
from utils.concurrency import start_load_monitoring, stop_load_monitoring

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)


class _TokenMaskingFilter(logging.Filter):
    """Hide the Telegram bot token from every log line."""

    _PATTERN = re.compile(r"bot\d+:[A-Za-z0-9_-]{20,}")

    def filter(self, record):
        try:
            # Render the full message first, so non-string args (e.g. httpx URL
            # objects) are masked too, then drop the args to avoid re-formatting.
            try:
                rendered = record.getMessage()
            except Exception:
                rendered = str(record.msg)
            masked = self._mask(rendered)
            if masked != rendered:
                record.msg = masked
                record.args = ()
            else:
                if isinstance(record.msg, str):
                    record.msg = self._mask(record.msg)
                if isinstance(record.args, tuple):
                    record.args = tuple(
                        self._mask(a) if isinstance(a, str) else a
                        for a in record.args
                    )
                elif isinstance(record.args, dict):
                    record.args = {
                        k: (self._mask(v) if isinstance(v, str) else v)
                        for k, v in record.args.items()
                    }
        except Exception:
            pass
        return True

    def _mask(self, text: str) -> str:
        if BOT_TOKEN and BOT_TOKEN in text:
            text = text.replace(BOT_TOKEN, "***")
        return self._PATTERN.sub("bot***:***", text)


logging.getLogger().addFilter(_TokenMaskingFilter())
logger = logging.getLogger(__name__)


def _env_int(name: str, default: int) -> int:
    """Read a positive integer from the environment, with a fallback."""
    try:
        value = int(os.getenv(name) or default)
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


async def post_init(application: Application) -> None:
    """Initialize background tasks after application startup."""
    # Each verification waits in a worker thread. The default pool holds a
    # small number of threads, so many runs at once would wait in a queue and
    # look stuck. The size can be raised on a bigger server.
    workers = _env_int("VERIFY_THREAD_WORKERS", 128)
    asyncio.get_running_loop().set_default_executor(
        ThreadPoolExecutor(max_workers=workers, thread_name_prefix="verify")
    )
    logger.info("Verification thread workers: %s", workers)
    await start_load_monitoring()
    try:
        await application.bot.set_my_commands(
            [
                BotCommand("menu", "Open interactive button menu"),
                BotCommand("start", "Start & show buttons"),
                BotCommand("verify", "Gemini One Pro (FREE)"),
                BotCommand("verify2", "ChatGPT Teacher K12 (FREE)"),
                BotCommand("verify3", "Spotify Student (FREE)"),
                BotCommand("verify5", "YouTube Student Premium (FREE)"),
                BotCommand("verify6", "ChatGPT Military (FREE)"),
                BotCommand("verify7", "Gemini One Own Email (FREE)"),
                BotCommand("history", "Recent verifications"),
                BotCommand("check", "Check verification status"),
                BotCommand("balance", "Free access status"),
                BotCommand("invite", "Share invite link"),
                BotCommand("about", "About this bot"),
                BotCommand("help", "Show all commands"),
            ]
        )
    except Exception as exc:
        logger.warning("Could not set bot command menu: %s", exc)


async def post_shutdown(application: Application) -> None:
    """Clean up background tasks on application shutdown."""
    await stop_load_monitoring()


class ResilientRequest(HTTPXRequest):
    """Telegram request that retries a dropped connection.

    A short network outage made the bot lose a reply and print a full
    traceback. Transport failures are retried here with a growing delay; a
    refusal from Telegram itself is passed through at once.
    """

    RETRY_DELAYS = (1.0, 3.0, 7.0)

    async def do_request(self, *args, **kwargs):
        for delay in self.RETRY_DELAYS:
            try:
                return await super().do_request(*args, **kwargs)
            except NetworkError as exc:
                logger.warning(
                    "Telegram connection failed (%s); retrying in %.0fs",
                    type(exc).__name__,
                    delay,
                )
                await asyncio.sleep(delay)
        return await super().do_request(*args, **kwargs)


async def error_handler(update: object, context) -> None:
    """Log the error and tell the user, so a failure is never silent."""
    if isinstance(context.error, NetworkError):
        # The connection was down, so a second message would fail too. One
        # short line is enough; a traceback here only hides real bugs.
        logger.warning("Telegram connection problem: %s", context.error)
        return
    logger.exception("Exception while handling an update: %s", context.error, exc_info=context.error)

    message = getattr(update, "effective_message", None)
    if message is None:
        return
    try:
        await message.reply_text(
            "⚠️ Something went wrong on our side.\n"
            "Please try again in a minute. If it repeats, send the last line of the bot log to the admin."
        )
    except Exception:
        logger.warning("Could not send the error notice to the user", exc_info=True)


def register_handlers(application: Application, db: Database) -> None:
    """Register every command and payment handler on the application."""
    # User commands (pass db via partial)
    application.add_handler(CommandHandler("start", partial(start_command, db=db)))
    application.add_handler(CommandHandler("menu", partial(menu_command, db=db)))
    application.add_handler(CommandHandler("about", partial(about_command, db=db)))
    application.add_handler(CommandHandler("help", partial(help_command, db=db)))
    application.add_handler(CommandHandler("balance", partial(balance_command, db=db)))
    application.add_handler(CommandHandler("qd", partial(checkin_command, db=db)))
    application.add_handler(CommandHandler("invite", partial(invite_command, db=db)))
    application.add_handler(CommandHandler("use", partial(use_command, db=db)))
    application.add_handler(CommandHandler("history", partial(history_command, db=db)))
    application.add_handler(CommandHandler("buy", partial(buy_command, db=db)))
    application.add_handler(CommandHandler("orders", partial(orders_command, db=db)))

    # Verification commands
    application.add_handler(CommandHandler("verify", partial(verify_command, db=db)))
    application.add_handler(CommandHandler("verify2", partial(verify2_command, db=db)))
    application.add_handler(CommandHandler("verify3", partial(verify3_command, db=db)))
    application.add_handler(CommandHandler("verify4", partial(verify4_command, db=db)))
    application.add_handler(CommandHandler("verify5", partial(verify5_command, db=db)))
    application.add_handler(CommandHandler("verify6", partial(verify6_command, db=db)))
    application.add_handler(CommandHandler("verify7", partial(verify7_command, db=db)))
    application.add_handler(CommandHandler("getV4Code", partial(getV4Code_command, db=db)))
    application.add_handler(CommandHandler("check", partial(check_command, db=db)))

    # Admin commands
    application.add_handler(CommandHandler("addbalance", partial(addbalance_command, db=db)))
    application.add_handler(CommandHandler("block", partial(block_command, db=db)))
    application.add_handler(CommandHandler("white", partial(white_command, db=db)))
    application.add_handler(CommandHandler("blacklist", partial(blacklist_command, db=db)))
    application.add_handler(CommandHandler("genkey", partial(genkey_command, db=db)))
    application.add_handler(CommandHandler("listkeys", partial(listkeys_command, db=db)))
    application.add_handler(CommandHandler("broadcast", partial(broadcast_command, db=db)))
    application.add_handler(CommandHandler("programs", partial(programs_command, db=db)))
    application.add_handler(CommandHandler("health", partial(health_command, db=db)))
    application.add_handler(CommandHandler("setprogram", partial(setprogram_command, db=db)))
    application.add_handler(CommandHandler("resetprogram", partial(resetprogram_command, db=db)))
    application.add_handler(CommandHandler("cleanhistory", partial(cleanhistory_command, db=db)))

    # Payment process (buying credits)
    application.add_handler(CommandHandler("confirmorder", partial(confirmorder_command, db=db)))
    application.add_handler(CommandHandler("cancelorder", partial(cancelorder_command, db=db)))
    application.add_handler(CommandHandler("refundorder", partial(refundorder_command, db=db)))
    application.add_handler(CommandHandler("paystats", partial(paystats_command, db=db)))
    application.add_handler(CommandHandler("setpackages", partial(setpackages_command, db=db)))
    application.add_handler(CommandHandler("resetpackages", partial(resetpackages_command, db=db)))
    application.add_handler(PreCheckoutQueryHandler(partial(precheckout_callback, db=db)))
    application.add_handler(
        MessageHandler(filters.SUCCESSFUL_PAYMENT, partial(successful_payment_handler, db=db))
    )
    application.add_handler(CallbackQueryHandler(partial(menu_callback, db=db)))
    # Registered last: handles bottom reply-keyboard buttons, pending menu
    # prompts (URL/ID), and /verify7 replies without swallowing commands.
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.SUCCESSFUL_PAYMENT,
            partial(text_input_router, db=db),
        )
    )


async def _async_main() -> None:
    """Async main entry point."""
    if not BOT_TOKEN:
        raise SystemExit(
            "BOT_TOKEN is not configured. Set the BOT_TOKEN environment variable "
            "(e.g. in .env) and restart the bot."
        )

    db: Optional[Database] = None
    application: Optional[Application] = None

    try:
        db = Database()

        # Load program ID overrides stored in the database (set via /setprogram)
        try:
            stored_settings = db.get_settings()
            applied = platforms.sync_overrides_from_settings(stored_settings)
            if applied:
                logger.info("Loaded %s program ID override(s) from the database", applied)
        except Exception as e:
            logger.warning("Failed to load stored program ID overrides: %s", e)

        # Warn about platforms with a missing or malformed program ID
        for info in platforms.describe_platforms():
            if not info["valid_program_id"]:
                logger.warning(
                    "Platform %s (%s) has an invalid programId (%r); "
                    "set %s in .env or use /setprogram",
                    info["key"],
                    info["command"],
                    info["program_id"],
                    info["program_id_env"],
                )

        # Report the CAPTCHA auto-solving state (API keys are never logged)
        for info in platforms.describe_platforms():
            service = info["captcha_service"]
            if service == "(disabled)":
                continue
            if info.get("captcha_ready"):
                logger.info(
                    "CAPTCHA auto-solving ready for %s (service=%s, type=%s)",
                    info["key"],
                    service,
                    info.get("captcha_task_type", "auto"),
                )
            else:
                missing = []
                if not info.get("captcha_service_supported", False):
                    missing.append("unsupported service")
                if not info["captcha_api_key_set"]:
                    missing.append("API key")
                if not info["captcha_sitekey_set"]:
                    missing.append("site key")
                logger.warning(
                    "CAPTCHA service %s is configured for %s but the %s is missing; "
                    "users will have to pass a manual CAPTCHA token",
                    service,
                    info["key"],
                    " and ".join(missing),
                )

        # Report free mode status
        logger.info("Free mode active: all verification features are 100% free (payments disabled)")

        application = (
            Application.builder()
            .token(BOT_TOKEN)
            .request(ResilientRequest())
            .get_updates_request(ResilientRequest())
            .concurrent_updates(True)
            .post_init(post_init)
            .post_shutdown(post_shutdown)
            .build()
        )

        register_handlers(application, db)

        # Register error handler
        application.add_error_handler(error_handler)

        # Graceful shutdown on SIGTERM / SIGINT
        loop = asyncio.get_running_loop()
        stop_event = asyncio.Event()

        def _request_stop():
            stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _request_stop)
            except NotImplementedError:
                pass

        await application.initialize()
        await post_init(application)
        await application.start()
        await application.updater.start_polling(drop_pending_updates=True)
        _phrases = [
            "The only way to do great work is to love what you do.",
            "In the middle of difficulty lies opportunity.",
            "It does not matter how slowly you go as long as you do not stop.",
            "The best time to plant a tree was 20 years ago. The second best time is now.",
            "Act as if what you do makes a difference. It does.",
        ]
        _phrase = random.choice(_phrases)
        logger.info("Welcome! ExaBot-verify server is starting up.")
        logger.info("Thought of the day: %s", _phrase)
        # Send the startup welcome to the administrator so it reaches Telegram,
        # not only the server log. A delivery failure must not stop the bot.
        if ADMIN_USER_ID and ADMIN_USER_ID != 123456789:
            try:
                await application.bot.send_message(
                    chat_id=ADMIN_USER_ID,
                    text=(
                        "👋 Welcome! ExaBot-verify server is starting up.\n\n"
                        f"💭 Thought of the day: {_phrase}"
                    ),
                )
            except Exception as exc:
                logger.warning("Could not send the startup welcome: %s", exc)
        else:
            logger.warning(
                "ADMIN_USER_ID is not set, so the startup welcome was not sent to Telegram."
            )
        logger.info("Bot is running. Waiting for stop signal...")
        await stop_event.wait()
        await application.updater.stop()
        await application.stop()
        await application.shutdown()
        await post_shutdown(application)
        logger.info("Bot stopped gracefully.")

    except Exception as e:
        logger.error("Fatal error during bot operation: %s", e)
        raise
    finally:
        if db:
            db.close_pool()
            logger.info("Database connection pool closed.")
        reset_solver_cache()


def main():
    """Main entry point (sync wrapper for backwards compatibility)."""
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
