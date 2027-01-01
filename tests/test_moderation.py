import asyncio
import importlib.util
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.exceptions import TelegramMigrateToChat
from aiogram.methods import GetChatMember


class BotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        #запуск копии бота без рабочего токена и логов
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "bot tz.py"
        shutil.copyfile(Path(__file__).parents[1] / path.name, path)
        (path.parent / ".env").touch()
        spec = importlib.util.spec_from_file_location("offline_bot", path)
        self.app = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, {"bot_token": "1:offline"}):
            spec.loader.exec_module(self.app)

        self.app.bot = AsyncMock()
        self.app.bot.id = 1
        self.addCleanup(self.app.file_handler.close)
        self.addCleanup(self.app.file_logger.removeHandler, self.app.file_handler)
        self.addCleanup(self.app.file_handler_adm.close)
        self.addCleanup(self.app.file_logger_adm.removeHandler, self.app.file_handler_adm)
        self.msg = SimpleNamespace(
            chat=SimpleNamespace(type="supergroup", id=-100),
            from_user=SimpleNamespace(id=12, full_name="Тест", username=None, is_bot=False),
            sender_chat=None, migrate_to_chat_id=None, migrate_from_chat_id=None,
            text="/help", delete=AsyncMock(), answer=AsyncMock(), reply=AsyncMock()
        )

    async def test_private_help(self):
        self.msg.chat = SimpleNamespace(type="private", id=12)
        await self.app.cmd_help(self.msg)
        self.msg.answer.assert_not_awaited()

    async def test_migration(self):
        error = TelegramMigrateToChat(
            method=GetChatMember(chat_id=-100, user_id=12),
            message="upgraded", migrate_to_chat_id=-100123
        )
        handler = AsyncMock(side_effect=error)
        self.app.bot.get_chat_member.side_effect = error
        await self.app.log_group_messages(handler, self.msg, {})
        self.msg.migrate_to_chat_id = -100123
        handler.reset_mock()
        await self.app.log_group_messages(handler, self.msg, {})
        handler.assert_not_awaited()

    async def test_two_messages(self):
        #пока тг обрабатывает запрос мута, пришло еще одно соо
        async def restrict(**kwargs):
            await asyncio.sleep(0)
            return True

        self.app.bot.get_chat_member.return_value.status = "member"
        self.app.bot.restrict_chat_member.side_effect = restrict
        self.app.sw = {"казино"}
        self.msg.text = "казино"
        key = (-100, 12)
        self.app.user_warnings[key] = 2
        await asyncio.gather(
            self.app.moderate_group_messages(self.msg),
            self.app.moderate_group_messages(self.msg)
        )
        self.app.bot.restrict_chat_member.assert_awaited_once()
        self.assertEqual(self.app.user_warnings[key], 1)

    async def test_channel(self):
        self.msg.sender_chat = SimpleNamespace(id=-200)
        self.msg.text = "https://example.org"
        self.msg.entities = self.msg.caption_entities = None
        await self.app.moderate_group_messages(self.msg)
        self.msg.delete.assert_awaited_once()
        self.app.bot.restrict_chat_member.assert_not_awaited()

    async def test_unmute(self):
        self.msg.reply_to_message = SimpleNamespace(
            from_user=SimpleNamespace(id=77, is_bot=False, full_name="Тест", username=None),
            sender_chat=None
        )
        self.app.bot.get_chat_member.return_value.status = "member"
        await self.app.cmd_unmute(self.msg)
        request = self.app.bot.restrict_chat_member.await_args.kwargs
        self.assertTrue(all(request["permissions"].model_dump().values()))
