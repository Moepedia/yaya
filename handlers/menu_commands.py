"""Interactive Button Menu and Callback Handlers"""
import logging
from typing import Any, Callable, Dict, Optional

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from config import ADMIN_USER_ID, CHANNEL_URL
from database_mysql import Database
from handlers.admin_commands import (
    blacklist_command,
    health_command,
    listkeys_command,
    programs_command,
)
from handlers.manual_email_commands import (
    cancel_session as cancel_verify7_session,
    has_active_session as has_verify7_session,
    manual_email_reply,
    trigger_auto_request as trigger_verify7_auto,
    verify7_command,
)
from handlers.user_commands import (
    about_command,
    balance_command,
    help_command,
    invite_command,
)
from handlers.verify_commands import (
    check_command,
    getV4Code_command,
    verify2_command,
    verify3_command,
    verify4_command,
    verify5_command,
    verify6_command,
    verify_command,
)
from utils import platforms
from utils.checks import reject_group_command
from utils.messages import get_about_message, get_help_message

logger = logging.getLogger(__name__)

# Pending user input after tapping an interactive menu button:
# user_id -> {"action": "verify"|"check"|"getv4code", "command": "/verify", "handler": fn, "title": str}
_pending_inputs: Dict[int, Dict[str, Any]] = {}

# Reply keyboard button labels (keep unique so they are safe to match as exact text)
BTN_MENU = "📋 Menu"
BTN_VERIFY = "🎓 Verify"
BTN_VERIFY7 = "📧 Own Email"
BTN_HISTORY = "📜 History"
BTN_CHECK = "🔍 Check ID"
BTN_HELP = "📖 Help"

_VERIFY_PLATFORMS: Dict[str, Dict[str, Any]] = {
    "verify": {
        "command": "/verify",
        "title": "Gemini One Pro",
        "handler": verify_command,
    },
    "verify2": {
        "command": "/verify2",
        "title": "ChatGPT Teacher K12",
        "handler": verify2_command,
    },
    "verify3": {
        "command": "/verify3",
        "title": "Spotify Student",
        "handler": verify3_command,
    },
    "verify4": {
        "command": "/verify4",
        "title": "Bolt.new Teacher",
        "handler": verify4_command,
    },
    "verify5": {
        "command": "/verify5",
        "title": "YouTube Student Premium",
        "handler": verify5_command,
    },
    "verify6": {
        "command": "/verify6",
        "title": "ChatGPT Military",
        "handler": verify6_command,
    },
    "verify7": {
        "command": "/verify7",
        "title": "Gemini One Pro (Own Email)",
        "handler": verify7_command,
    },
}


async def reply_with_markup(
    message, text: str, reply_markup=None, parse_mode: Optional[str] = None
):
    """Reply with optional markup, falling back cleanly for minimal test fakes."""
    if reply_markup is not None:
        try:
            return await message.reply_text(
                text, parse_mode=parse_mode, reply_markup=reply_markup
            )
        except TypeError:
            pass
    return await message.reply_text(text, parse_mode=parse_mode)


def persistent_reply_keyboard() -> ReplyKeyboardMarkup:
    """Compact bottom keyboard so users can open menus without typing commands."""
    return ReplyKeyboardMarkup(
        [
            [BTN_MENU, BTN_VERIFY, BTN_VERIFY7],
            [BTN_HISTORY, BTN_CHECK, BTN_HELP],
        ],
        resize_keyboard=True,
    )


def main_menu_keyboard(is_admin: bool = False) -> InlineKeyboardMarkup:
    """Build the interactive main menu inline keyboard."""
    rows = [
        [
            InlineKeyboardButton("🎓 Gemini One Pro", callback_data="menu:pick:verify"),
            InlineKeyboardButton("👨‍🏫 ChatGPT K12", callback_data="menu:pick:verify2"),
        ],
        [
            InlineKeyboardButton("🎵 Spotify Student", callback_data="menu:pick:verify3"),
            InlineKeyboardButton("🎬 YouTube Student", callback_data="menu:pick:verify5"),
        ],
        [
            InlineKeyboardButton("🎖️ ChatGPT Military", callback_data="menu:pick:verify6"),
            InlineKeyboardButton("📧 Gemini (Own Email)", callback_data="menu:pick:verify7"),
        ],
        [
            InlineKeyboardButton("📜 History", callback_data="menu:action:history"),
            InlineKeyboardButton("🔍 Check Status", callback_data="menu:action:check"),
        ],
        [
            InlineKeyboardButton("🎉 Free Status", callback_data="menu:action:balance"),
            InlineKeyboardButton("🎁 Invite Link", callback_data="menu:action:invite"),
        ],
        [
            InlineKeyboardButton("ℹ️ About", callback_data="menu:action:about"),
            InlineKeyboardButton("📖 Help", callback_data="menu:action:help"),
        ],
    ]
    if is_admin:
        rows.append(
            [InlineKeyboardButton("🛠 Admin Panel", callback_data="menu:action:admin")]
        )
    if CHANNEL_URL and CHANNEL_URL.startswith(("http://", "https://")):
        rows.append([InlineKeyboardButton("📣 Channel", url=CHANNEL_URL)])
    return InlineKeyboardMarkup(rows)


def verify_platforms_keyboard() -> InlineKeyboardMarkup:
    """Build the verification-platform picker inline keyboard."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🎓 Gemini One Pro", callback_data="menu:pick:verify"),
                InlineKeyboardButton("👨‍🏫 ChatGPT K12", callback_data="menu:pick:verify2"),
            ],
            [
                InlineKeyboardButton("🎵 Spotify Student", callback_data="menu:pick:verify3"),
                InlineKeyboardButton("🎬 YouTube Student", callback_data="menu:pick:verify5"),
            ],
            [
                InlineKeyboardButton("🎖️ ChatGPT Military", callback_data="menu:pick:verify6"),
                InlineKeyboardButton("📧 Gemini (Own Email)", callback_data="menu:pick:verify7"),
            ],
            [
                InlineKeyboardButton("⛔ Bolt.new (Closed)", callback_data="menu:pick:verify4"),
                InlineKeyboardButton("🔑 Check V4 Code", callback_data="menu:action:getv4code"),
            ],
            [InlineKeyboardButton("🔙 Main Menu", callback_data="menu:home")],
        ]
    )


def back_to_menu_keyboard() -> InlineKeyboardMarkup:
    """Single-button keyboard returning to the main menu."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("🔙 Main Menu", callback_data="menu:home")]]
    )


def cancel_input_keyboard() -> InlineKeyboardMarkup:
    """Keyboard shown while waiting for a pasted URL or ID."""
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("❌ Cancel", callback_data="menu:cancel")]]
    )


def admin_menu_keyboard() -> InlineKeyboardMarkup:
    """Inline keyboard for administrator shortcuts."""
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("🩺 Health", callback_data="menu:admin:health"),
                InlineKeyboardButton("🧩 Programs", callback_data="menu:admin:programs"),
            ],
            [
                InlineKeyboardButton("🔑 List Keys", callback_data="menu:admin:listkeys"),
                InlineKeyboardButton("🚫 Blacklist", callback_data="menu:admin:blacklist"),
            ],
            [InlineKeyboardButton("🔙 Main Menu", callback_data="menu:home")],
        ]
    )


def _main_menu_text(full_name: str = "") -> str:
    greeting = f"👋 Hi, {full_name}!\n" if full_name else ""
    return (
        f"{greeting}"
        "📋 Main Menu — SheerID Verification Bot\n"
        "━━━━━━━━━━━━━━\n"
        "🎉 All verification features are 100% FREE & unlimited.\n\n"
        "Tap a platform button below to start without typing any command:"
    )


def _ensure_registered(update: Update, db: Database) -> bool:
    """Ensure the Telegram user exists in DB when interacting via menu/buttons."""
    user = getattr(update, "effective_user", None)
    if user is None:
        return False
    if db.user_exists(user.id):
        return True
    return bool(
        db.create_user(
            user.id,
            getattr(user, "username", "") or "",
            getattr(user, "full_name", "") or "",
            None,
        )
    )


class _CallbackUpdateAdapter:
    """Adapt a CallbackQuery update so command handlers can reply to its message."""

    def __init__(self, update: Update):
        self.effective_user = update.effective_user
        self.effective_chat = update.effective_chat
        self.message = update.callback_query.message


async def _show_or_edit_menu(
    message, text: str, reply_markup: InlineKeyboardMarkup, edit: bool = False
) -> None:
    if edit:
        try:
            await message.edit_text(text, reply_markup=reply_markup)
            return
        except TelegramError:
            pass
    await reply_with_markup(message, text, reply_markup=reply_markup)


def _build_history_view(db: Database, user_id: int):
    records = db.get_user_verifications(user_id) or []
    if not records:
        return (
            "📭 No verifications yet.\n\n"
            "Tap a platform below to start your first free verification:",
            verify_platforms_keyboard(),
        )

    status_icons = {"success": "✅", "pending": "⏳", "failed": "❌"}
    lines = ["📜 Your recent verifications", ""]
    buttons = []
    for record in records[:10]:
        icon = status_icons.get(record.get("status"), "•")
        created = record.get("created_at") or ""
        vtype = record.get("verification_type") or "unknown"
        vid = record.get("verification_id") or ""
        lines.append(
            f"{icon} {created} - {vtype} [{record.get('status', 'unknown')}]\n"
            f"   id: {vid}"
        )
        if vid and len(buttons) < 5:
            short_id = vid[:12] + ("…" if len(vid) > 12 else "")
            buttons.append(
                [
                    InlineKeyboardButton(
                        f"🔍 Check {vtype} ({short_id})",
                        callback_data=f"menu:checkid:{vid}",
                    )
                ]
            )

    lines.append("")
    lines.append("Tap any button below to check its live status:")
    buttons.append(
        [
            InlineKeyboardButton("🔄 Refresh", callback_data="menu:action:history"),
            InlineKeyboardButton("🔙 Main Menu", callback_data="menu:home"),
        ]
    )
    return "\n".join(lines), InlineKeyboardMarkup(buttons)


async def _prompt_for_platform(
    message, user_id: int, key: str, edit: bool = False
) -> None:
    meta = _VERIFY_PLATFORMS.get(key)
    if not meta:
        await _show_or_edit_menu(
            message, _main_menu_text(), main_menu_keyboard(), edit=edit
        )
        return

    if key == "verify4":
        platform = platforms.get_platform("bolt")
        if platform and platform.disabled:
            await _show_or_edit_menu(
                message,
                f"⛔ {platform.name} is closed.\n"
                f"{platform.closed_note or 'The offer is no longer available.'}\n"
                "No credits were charged.",
                InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "🔑 Check V4 Code", callback_data="menu:action:getv4code"
                            )
                        ],
                        [InlineKeyboardButton("🔙 Main Menu", callback_data="menu:home")],
                    ]
                ),
                edit=edit,
            )
            return

    cancel_verify7_session(user_id)
    _pending_inputs[user_id] = {
        "action": "verify",
        "key": key,
        "command": meta["command"],
        "title": meta["title"],
    }
    text = (
        f"📘 {meta['title']} (100% FREE)\n"
        "━━━━━━━━━━━━━━\n"
        "🔗 Paste and send your SheerID verification URL now.\n"
        f"(No need to type {meta['command']})\n\n"
        "Example:\n"
        "https://services.sheerid.com/verify/xxx/?verificationId=xxx"
    )
    await _show_or_edit_menu(message, text, cancel_input_keyboard(), edit=edit)


async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle /menu command - show interactive button menu."""
    if await reject_group_command(update):
        return

    user = update.effective_user
    user_id = user.id
    if db.is_user_blocked(user_id):
        await update.message.reply_text("You are blocked and cannot use this feature.")
        return

    _ensure_registered(update, db)
    _pending_inputs.pop(user_id, None)
    is_admin = user_id == ADMIN_USER_ID
    await reply_with_markup(
        update.message,
        _main_menu_text(getattr(user, "full_name", "") or ""),
        reply_markup=main_menu_keyboard(is_admin=is_admin),
    )


async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database):
    """Handle all inline keyboard callbacks for menus and interactive flows."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    user = update.effective_user
    user_id = user.id
    data = query.data or ""
    message = query.message
    is_admin = user_id == ADMIN_USER_ID

    if db.is_user_blocked(user_id):
        await reply_with_markup(message, "You are blocked and cannot use this feature.")
        return

    _ensure_registered(update, db)

    if data == "menu:home":
        _pending_inputs.pop(user_id, None)
        await _show_or_edit_menu(
            message,
            _main_menu_text(getattr(user, "full_name", "") or ""),
            main_menu_keyboard(is_admin=is_admin),
            edit=True,
        )
        return

    if data == "menu:cancel":
        _pending_inputs.pop(user_id, None)
        cancel_verify7_session(user_id)
        await _show_or_edit_menu(
            message,
            _main_menu_text(getattr(user, "full_name", "") or ""),
            main_menu_keyboard(is_admin=is_admin),
            edit=True,
        )
        return

    if data.startswith("menu:pick:"):
        key = data.split(":", 2)[2]
        await _prompt_for_platform(message, user_id, key, edit=True)
        return

    if data == "menu:action:history":
        _pending_inputs.pop(user_id, None)
        text, markup = _build_history_view(db, user_id)
        await _show_or_edit_menu(message, text, markup, edit=True)
        return

    if data == "menu:action:check":
        cancel_verify7_session(user_id)
        _pending_inputs[user_id] = {"action": "check"}
        await _show_or_edit_menu(
            message,
            "🔍 Check Verification Status\n"
            "━━━━━━━━━━━━━━\n"
            "Send your Verification ID now (no /check command needed),\n"
            "or open 📜 History to tap an existing ID.",
            InlineKeyboardMarkup(
                [
                    [InlineKeyboardButton("📜 Open History", callback_data="menu:action:history")],
                    [InlineKeyboardButton("❌ Cancel", callback_data="menu:cancel")],
                ]
            ),
            edit=True,
        )
        return

    if data == "menu:action:getv4code":
        cancel_verify7_session(user_id)
        _pending_inputs[user_id] = {"action": "getv4code"}
        await _show_or_edit_menu(
            message,
            "🔑 Check Bolt.new V4 Code\n"
            "━━━━━━━━━━━━━━\n"
            "Send the Verification ID now (no /getV4Code command needed).",
            cancel_input_keyboard(),
            edit=True,
        )
        return

    if data.startswith("menu:checkid:"):
        vid = data.split(":", 2)[2].strip()
        adapted = _CallbackUpdateAdapter(update)
        context.args = [vid] if vid else []
        await check_command(adapted, context, db)
        return

    if data == "menu:action:balance":
        await _show_or_edit_menu(
            message,
            "🎉 Account Status: 100% FREE (Unlimited)\n\n"
            "All verification features are completely free — no credits are required or deducted.",
            back_to_menu_keyboard(),
            edit=True,
        )
        return

    if data == "menu:action:invite":
        adapted = _CallbackUpdateAdapter(update)
        await invite_command(adapted, context, db)
        return

    if data == "menu:action:about":
        await _show_or_edit_menu(
            message, get_about_message(), back_to_menu_keyboard(), edit=True
        )
        return

    if data == "menu:action:help":
        await _show_or_edit_menu(
            message,
            get_help_message(is_admin=is_admin),
            back_to_menu_keyboard(),
            edit=True,
        )
        return

    if data == "menu:action:admin":
        if not is_admin:
            await reply_with_markup(message, "You are not authorized to use this command.")
            return
        await _show_or_edit_menu(
            message,
            "🛠 Admin Panel\n━━━━━━━━━━━━━━\nChoose an admin action:",
            admin_menu_keyboard(),
            edit=True,
        )
        return

    if data.startswith("menu:admin:"):
        if not is_admin:
            await reply_with_markup(message, "You are not authorized to use this command.")
            return
        action = data.split(":", 2)[2]
        adapted = _CallbackUpdateAdapter(update)
        context.args = []
        admin_map: Dict[str, Callable] = {
            "health": health_command,
            "programs": programs_command,
            "listkeys": listkeys_command,
            "blacklist": blacklist_command,
        }
        handler = admin_map.get(action)
        if handler:
            await handler(adapted, context, db)
        return

    if data == "verify7:auto":
        await trigger_verify7_auto(update, context, db)
        return

    if data == "verify7:cancel":
        cancel_verify7_session(user_id)
        await _show_or_edit_menu(
            message,
            "Stopped.\nThe verification link stays open at SheerID; tap a button below whenever you are ready.",
            back_to_menu_keyboard(),
            edit=True,
        )
        return


async def text_input_router(
    update: Update, context: ContextTypes.DEFAULT_TYPE, db: Database
) -> None:
    """Route reply-keyboard taps, pending button prompts, and /verify7 replies."""
    message = getattr(update, "message", None)
    user = getattr(update, "effective_user", None)
    if message is None or user is None:
        return

    text = (message.text or "").strip()
    if not text:
        return

    user_id = user.id

    # Bottom persistent reply-keyboard shortcuts work at any time.
    if text in (BTN_MENU, BTN_VERIFY, BTN_VERIFY7, BTN_HISTORY, BTN_CHECK, BTN_HELP):
        _pending_inputs.pop(user_id, None)
        if db.is_user_blocked(user_id):
            await message.reply_text("You are blocked and cannot use this feature.")
            return
        _ensure_registered(update, db)
        is_admin = user_id == ADMIN_USER_ID
        if text == BTN_MENU:
            await reply_with_markup(
                message,
                _main_menu_text(getattr(user, "full_name", "") or ""),
                reply_markup=main_menu_keyboard(is_admin=is_admin),
            )
            return
        if text == BTN_VERIFY:
            await reply_with_markup(
                message,
                "🎓 Select a Verification Platform (100% FREE):",
                reply_markup=verify_platforms_keyboard(),
            )
            return
        if text == BTN_VERIFY7:
            await _prompt_for_platform(message, user_id, "verify7", edit=False)
            return
        if text == BTN_HISTORY:
            view_text, markup = _build_history_view(db, user_id)
            await reply_with_markup(message, view_text, reply_markup=markup)
            return
        if text == BTN_CHECK:
            cancel_verify7_session(user_id)
            _pending_inputs[user_id] = {"action": "check"}
            await reply_with_markup(
                message,
                "🔍 Send your Verification ID now (no /check command needed):",
                reply_markup=cancel_input_keyboard(),
            )
            return
        if text == BTN_HELP:
            await help_command(update, context, db)
            return

    # If the user tapped a menu prompt (e.g. "paste SheerID URL") and now sends the input
    pending = _pending_inputs.get(user_id)
    if pending and not has_verify7_session(user_id):
        if text.lower() in ("cancel", "/cancel", "batal"):
            _pending_inputs.pop(user_id, None)
            await reply_with_markup(
                message,
                "Cancelled.",
                reply_markup=main_menu_keyboard(is_admin=(user_id == ADMIN_USER_ID)),
            )
            return

        _pending_inputs.pop(user_id, None)
        action = pending.get("action")
        if action == "verify":
            meta = _VERIFY_PLATFORMS.get(pending.get("key", ""))
            if meta is None:
                return
            context.args = text.split()
            await meta["handler"](update, context, db)
            return
        if action == "check":
            context.args = [text.split()[0]]
            await check_command(update, context, db)
            return
        if action == "getv4code":
            context.args = [text.split()[0]]
            await getV4Code_command(update, context, db)
            return

    # Otherwise, forward to /verify7's multi-step email/code handler.
    await manual_email_reply(update, context, db)
