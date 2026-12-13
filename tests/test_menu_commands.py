"""Tests for interactive button menus, callback queries, and no-typing flows."""
import asyncio
import unittest
from unittest import mock

from telegram import InlineKeyboardMarkup, ReplyKeyboardMarkup

from handlers import menu_commands as menu


class FakeMessage:
    def __init__(self, text=""):
        self.text = text
        self.replies = []
        self.edits = []
        self.markups = []

    async def reply_text(self, text, parse_mode=None, reply_markup=None):
        self.replies.append(text)
        self.markups.append(reply_markup)
        return self

    async def edit_text(self, text, parse_mode=None, reply_markup=None):
        self.edits.append(text)
        self.markups.append(reply_markup)
        return self


class FakeUser:
    def __init__(self, user_id=100, username="tester", full_name="Test Er"):
        self.id = user_id
        self.username = username
        self.full_name = full_name


class FakeChat:
    id = 555
    type = "private"


class FakeCallbackQuery:
    def __init__(self, data, message=None):
        self.data = data
        self.message = message or FakeMessage()
        self.answered = False

    async def answer(self):
        self.answered = True


class FakeUpdate:
    def __init__(self, user_id=100, text="", callback_data=None):
        self.effective_user = FakeUser(user_id)
        self.effective_chat = FakeChat()
        self.message = FakeMessage(text=text)
        self.callback_query = (
            FakeCallbackQuery(callback_data, self.message)
            if callback_data is not None
            else None
        )


class FakeContext:
    def __init__(self, args=None):
        self.args = list(args or [])
        self.bot = type("Bot", (), {"username": "projekmybot"})()


class FakeDB:
    def __init__(self, exists=True, blocked=False):
        self.exists = exists
        self.blocked = blocked
        self.created = []
        self.verifications = []

    def is_user_blocked(self, user_id):
        return self.blocked

    def user_exists(self, user_id):
        return self.exists or any(c[0] == user_id for c in self.created)

    def create_user(self, user_id, username, full_name, invited_by=None):
        self.created.append((user_id, username, full_name, invited_by))
        return True

    def get_user(self, user_id):
        return {"user_id": user_id, "balance": 0}

    def get_user_verifications(self, user_id):
        return list(self.verifications)


class MenuTests(unittest.TestCase):
    def setUp(self):
        menu._pending_inputs.clear()

    def test_menu_command_shows_inline_buttons(self):
        update = FakeUpdate()
        db = FakeDB(exists=False)
        asyncio.run(menu.menu_command(update, FakeContext(), db))
        self.assertEqual(len(db.created), 1)
        self.assertIn("Main Menu", update.message.replies[0])
        self.assertIsInstance(update.message.markups[0], InlineKeyboardMarkup)

    def test_persistent_keyboard_has_expected_buttons(self):
        kb = menu.persistent_reply_keyboard()
        self.assertIsInstance(kb, ReplyKeyboardMarkup)
        labels = [btn.text for row in kb.keyboard for btn in row]
        self.assertIn(menu.BTN_MENU, labels)
        self.assertIn(menu.BTN_VERIFY, labels)
        self.assertIn(menu.BTN_HISTORY, labels)

    def test_clicking_platform_button_then_pasting_url_runs_verifier_without_command(self):
        db = FakeDB()
        cb_update = FakeUpdate(callback_data="menu:pick:verify3")
        asyncio.run(menu.menu_callback(cb_update, FakeContext(), db))
        self.assertTrue(cb_update.callback_query.answered)
        self.assertIn("Spotify Student", cb_update.message.edits[0])
        self.assertIn(100, menu._pending_inputs)

        called = {}

        async def fake_verify3(update, context, db):
            called["args"] = list(context.args)

        url = "https://services.sheerid.com/verify/abc/?verificationId=cafe1234"
        text_update = FakeUpdate(text=url)
        with mock.patch.dict(
            menu._VERIFY_PLATFORMS["verify3"], {"handler": fake_verify3}
        ):
            asyncio.run(menu.text_input_router(text_update, FakeContext(), db))

        self.assertEqual(called["args"], [url])
        self.assertNotIn(100, menu._pending_inputs)

    def test_clicking_check_button_then_pasting_id_runs_check_without_command(self):
        db = FakeDB()
        cb_update = FakeUpdate(callback_data="menu:action:check")
        asyncio.run(menu.menu_callback(cb_update, FakeContext(), db))
        self.assertIn(100, menu._pending_inputs)

        called = {}

        async def fake_check(update, context, db):
            called["args"] = list(context.args)

        text_update = FakeUpdate(text="6929436b50d7dc18638890d0")
        with mock.patch.object(menu, "check_command", fake_check):
            asyncio.run(menu.text_input_router(text_update, FakeContext(), db))

        self.assertEqual(called["args"], ["6929436b50d7dc18638890d0"])
        self.assertNotIn(100, menu._pending_inputs)

    def test_history_view_includes_clickable_check_buttons(self):
        db = FakeDB()
        db.verifications = [
            {
                "created_at": "2026-12-13 14:00:00",
                "verification_type": "spotify_student",
                "status": "pending",
                "verification_id": "abc123456789",
            }
        ]
        cb_update = FakeUpdate(callback_data="menu:action:history")
        asyncio.run(menu.menu_callback(cb_update, FakeContext(), db))
        markup = cb_update.message.markups[0]
        callbacks = [btn.callback_data for row in markup.inline_keyboard for btn in row]
        self.assertIn("menu:checkid:abc123456789", callbacks)

    def test_reply_keyboard_verify_opens_platform_picker(self):
        db = FakeDB()
        update = FakeUpdate(text=menu.BTN_VERIFY)
        asyncio.run(menu.text_input_router(update, FakeContext(), db))
        self.assertIn("Select a Verification Platform", update.message.replies[0])
        self.assertIsInstance(update.message.markups[0], InlineKeyboardMarkup)

    def test_cancel_callback_clears_pending_state_and_returns_home(self):
        db = FakeDB()
        menu._pending_inputs[100] = {"action": "check"}
        cb_update = FakeUpdate(callback_data="menu:cancel")
        asyncio.run(menu.menu_callback(cb_update, FakeContext(), db))
        self.assertNotIn(100, menu._pending_inputs)
        self.assertIn("Main Menu", cb_update.message.edits[0])


if __name__ == "__main__":
    unittest.main()
