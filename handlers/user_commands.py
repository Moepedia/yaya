"""User Command Handlers"""
import logging
from typing import Optional

from telegram import Update
from telegram.ext import ContextTypes

from config import ADMIN_USER_ID, CHECKIN_REWARD
from database_mysql import Database
from utils.checks import reject_group_command
from utils.messages import (
    get_about_message,
    get_help_message,
    get_welcome_message,
)

logger = logging.getLogger(__name__)


async def _reply_with_markup(message, text: str, reply_markup=None):
    """Send reply_markup when supported, falling back cleanly for test fakes."""
    if reply_markup is not None:
        try:
            return await message.reply_text(text, reply_markup=reply_markup)
        except TypeError:
            pass
    return await message.reply_text(text)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /start command."""
    if await reject_group_command(update):
        return

    from handlers.menu_commands import main_menu_keyboard, persistent_reply_keyboard

    user = update.effective_user
    user_id = user.id
    username = user.username or ""
    full_name = user.full_name or ""
    is_admin = user_id == ADMIN_USER_ID

    if db.user_exists(user_id):
        # Update profile info if changed
        if not db.update_user_profile(user_id, username, full_name):
            logger.warning("Failed to update profile for user %s", user_id)

        await _reply_with_markup(
            update.message,
            "⌨️ Quick menu buttons enabled below — tap 📋 Menu anytime.",
            reply_markup=persistent_reply_keyboard(),
        )
        await _reply_with_markup(
            update.message,
            f"Welcome back, {full_name}!\n"
            "Your account is already registered — all features are 100% free & unlimited.\n"
            "Tap a button below to start without typing:",
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
        return

    invited_by: Optional[int] = None
    if context.args:
        try:
            invited_by = int(context.args[0])
        except Exception:
            invited_by = None
        if invited_by == user_id:
            # Ignore self-referral attempts
            invited_by = None
        elif invited_by is not None and not db.user_exists(invited_by):
            invited_by = None

    if db.create_user(user_id, username, full_name, invited_by):
        welcome_msg = get_welcome_message(full_name, bool(invited_by))
        await _reply_with_markup(
            update.message,
            "⌨️ Quick menu buttons enabled below — tap 📋 Menu anytime.",
            reply_markup=persistent_reply_keyboard(),
        )
        await _reply_with_markup(
            update.message,
            welcome_msg,
            reply_markup=main_menu_keyboard(is_admin=is_admin),
        )
    else:
        await update.message.reply_text("Registration failed. Please try again later.")


async def about_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /about command."""
    if await reject_group_command(update):
        return

    from handlers.menu_commands import back_to_menu_keyboard

    await _reply_with_markup(
        update.message,
        get_about_message(),
        reply_markup=back_to_menu_keyboard(),
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /help command."""
    if await reject_group_command(update):
        return

    from handlers.menu_commands import main_menu_keyboard

    user_id = update.effective_user.id
    is_admin = user_id == ADMIN_USER_ID
    await _reply_with_markup(
        update.message,
        get_help_message(is_admin),
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )


async def balance_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /balance command."""
    if await reject_group_command(update):
        return

    user_id = update.effective_user.id

    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    user = db.get_user(user_id)
    if not user:
        await update.message.reply_text("Please register first using /start.")
        return

    from handlers.menu_commands import back_to_menu_keyboard

    await _reply_with_markup(
        update.message,
        "🎉 Account Status: 100% FREE (Unlimited)\n\n"
        "All verification features are completely free — no credits are required or deducted.",
        reply_markup=back_to_menu_keyboard(),
    )


async def checkin_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /qd daily check-in command."""
    user_id = update.effective_user.id

    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    if not db.user_exists(user_id):
        await update.message.reply_text("Please register first using /start.")
        return

    if not db.can_checkin(user_id):
        await update.message.reply_text("❌ You have already checked in today. Please come back tomorrow.")
        return

    if db.checkin(user_id):
        await update.message.reply_text(
            f"✅ Check-in successful! (+{CHECKIN_REWARD} bonus)\n"
            "ℹ️ All verifications are already 100% free and unlimited — no credits needed."
        )
    else:
        await update.message.reply_text("❌ You have already checked in today. Please come back tomorrow.")


async def invite_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /invite command."""
    if await reject_group_command(update):
        return

    user_id = update.effective_user.id

    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    if not db.user_exists(user_id):
        await update.message.reply_text("Please register first using /start.")
        return

    bot_username = context.bot.username
    invite_link = f"https://t.me/{bot_username}?start={user_id}"

    await update.message.reply_text(
        f"🎁 Your personal invite link:\n{invite_link}\n\n"
        "Share this bot with friends — all verification features are 100% free and unlimited!"
    )


async def history_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /history command - show the user's recent verifications."""
    if await reject_group_command(update):
        return

    user_id = update.effective_user.id

    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    if not db.user_exists(user_id):
        await update.message.reply_text("Please register first using /start.")
        return

    from handlers.menu_commands import _build_history_view

    text, markup = _build_history_view(db, user_id)
    await _reply_with_markup(update.message, text, reply_markup=markup)


async def use_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /use command - redeem a key."""
    if await reject_group_command(update):
        return

    user_id = update.effective_user.id

    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    if not db.user_exists(user_id):
        await update.message.reply_text("Please register first using /start.")
        return

    if not context.args:
        await update.message.reply_text(
            "Usage: /use <key>\n\nExample: /use starter20"
        )
        return

    key_code = context.args[0].strip()
    result = db.use_card_key(key_code, user_id)

    if result is None:
        await update.message.reply_text("Key does not exist. Please check and try again.")
    elif result == -1:
        await update.message.reply_text("This key has reached its maximum number of uses.")
    elif result == -2:
        await update.message.reply_text("This key has expired.")
    elif result == -3:
        await update.message.reply_text("You have already redeemed this key.")
    else:
        await update.message.reply_text(
            f"✅ Key redeemed successfully!\n"
            f"Credits added: {result}\n"
            "ℹ️ Note: all verification features are already 100% free and unlimited."
        )
