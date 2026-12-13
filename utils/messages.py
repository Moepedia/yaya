"""Message Templates"""
import random
from typing import Sequence

from config import CHANNEL_URL, HELP_NOTION_URL


def pick(options: Sequence[str]) -> str:
    """Return one of several wordings, so repeated states do not repeat."""
    return random.choice(tuple(options))


def get_welcome_message(full_name: str, invited_by: bool = False) -> str:
    """Build the /start welcome message."""
    msg = (
        f"🎉 Welcome, {full_name}!\n"
        "━━━━━━━━━━━━━━\n"
        "✅ Account ready — all verification features are 100% FREE & unlimited!\n"
    )
    if invited_by:
        msg += (
            "🎁 You joined via an invite link — "
            "welcome aboard!\n"
        )

    msg += (
        "\n🚀 Tap any button below to start without typing!\n"
        "• /menu — open the button menu anytime\n"
        "• /about — what this bot does\n"
        "• /help — every command\n"
        f"\n📣 Channel: {CHANNEL_URL}"
    )
    return msg


def get_about_message() -> str:
    """Build the /about message."""
    return (
        "🤖 SheerID Verification Bot (Free Edition)\n"
        "━━━━━━━━━━━━━━\n"
        "Automated SheerID checks for students, teachers and military.\n"
        "\n"
        "🎓 Platforms\n"
        "• Gemini One Pro — /verify (FREE)\n"
        "• ChatGPT Teacher K12 — /verify2 (FREE)\n"
        "• Spotify Student — /verify3 (FREE)\n"
        "• Bolt.new Teacher — /verify4 (closed)\n"
        "• YouTube Student Premium — /verify5 (FREE)\n"
        "• ChatGPT Military — /verify6 (FREE)\n"
        "• Gemini One Pro with your own email — /verify7 (FREE)\n"
        "\n"
        "🎉 Pricing\n"
        "• 100% FREE — unlimited verifications, no credits or payment required.\n"
        f"\n📣 Channel: {CHANNEL_URL}"
        "\n\n📖 /help lists every command."
    )


def get_help_message(is_admin: bool = False) -> str:
    """Build the /help message."""
    msg = (
        "📖 SheerID Verification Bot — Help\n"
        "━━━━━━━━━━━━━━\n"
        "👤 ACCOUNT\n"
        "/start — create your account & enable buttons\n"
        "/menu — open interactive button menu\n"
        "/about — what this bot does\n"
        "/balance — account status (free & unlimited)\n"
        "/history — your recent runs\n"
        "/qd — daily check-in (optional; all features are free)\n"
        "/invite — share your invite link\n"
        "/use <key> — redeem a code (optional)\n"
        "/buy — pricing info (100% free)\n"
        "/orders — your order history\n"
        "\n🎓 VERIFICATIONS\n"
        "/verify <url> — Gemini One Pro (FREE)\n"
        "/verify2 <url> — ChatGPT Teacher K12 (FREE)\n"
        "/verify3 <url> — Spotify Student (FREE)\n"
        "/verify4 <url> — Bolt.new Teacher (closed)\n"
        "/verify5 <url> — YouTube Student Premium (FREE)\n"
        "/verify6 <url> — ChatGPT Military (FREE)\n"
        "/verify7 <url> — Gemini One Pro with your own email (FREE);\n"
        "   the bot asks for the name, the address and the SheerID code\n"
        "\n🔧 TOOLS\n"
        "/getV4Code <id> — Bolt.new verification code\n"
        "/check <id> — status of any verification\n"
        "/help — this screen\n"
        f"📚 Troubleshooting guide: {HELP_NOTION_URL}\n"
    )

    if is_admin:
        msg += (
            "\n🛠 ADMIN\n"
            "/addbalance <user_id> <amount> — add credits\n"
            "/block <user_id> — block a user\n"
            "/white <user_id> — unblock a user\n"
            "/blacklist — blocked users\n"
            "/genkey <key> <credits> [max_uses] [expire_days] — new key\n"
            "/listkeys — all keys\n"
            "/broadcast <text> — message every user\n"
            "/programs — program IDs and CAPTCHA state\n"
            "/health — database, CAPTCHA, concurrency\n"
            "/setprogram <platform> <program_id> — set an ID\n"
            "/resetprogram <platform> — drop an override\n"
            "/cleanhistory [days|all] — old records\n"
            "/confirmorder <order_id> [reference] — confirm a payment\n"
            "/cancelorder <order_id> — cancel a pending order\n"
            "/refundorder <order_id> [stars] — refund a paid order "
            "(Stars are refunded by Telegram)\n"
            "/paystats — payment totals\n"
            "/setpackages <json> — edit the packages\n"
            "/resetpackages — default packages\n"
        )

    return msg


def get_insufficient_balance_message(current_balance: int) -> str:
    """Build the free-access notice (no credits required)."""
    return (
        "🎉 Free Mode Active\n"
        "━━━━━━━━━━━━━━\n"
        "All verification features are 100% free — no credits are required."
    )


def get_verify_usage_message(command: str, service_name: str) -> str:
    """Build usage instructions for a verification command."""
    return (
        f"📘 {command} — {service_name}\n"
        "━━━━━━━━━━━━━━\n"
        f"Usage: {command} <SheerID URL> [captcha_token]\n"
        "\n📋 Example\n"
        f"{command} https://services.sheerid.com/verify/xxx/?verificationId=xxx\n"
        "\n🔗 Get the URL\n"
        f"1. Open the {service_name} verification page\n"
        "2. Start the verification flow\n"
        "3. Copy the full URL from the address bar\n"
        f"4. Send it with {command}\n"
        "\n⚠️ A CAPTCHA rejection stops the attempt. Continue on the official\n"
        "page; never copy or reuse a token from a submitted request.\n"
        "\n🧪 Authorized test input\n"
        f"{command} <verification_url> <captcha_token>"
    )
