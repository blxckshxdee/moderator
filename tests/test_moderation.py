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
