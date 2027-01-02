import asyncio
import importlib.util
import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest
from bench.benchmark import find_duplicates, make_texts
import textcore


@pytest.fixture
def app(tmp_path, monkeypatch):
    #запускаем копию бота в отдельной папке без настоящего токена и логов
    path = tmp_path / "bot tz.py"
    shutil.copyfile(Path(__file__).parents[1] / "bot tz.py", path)
    (tmp_path / ".env").touch()
    monkeypatch.setenv("bot_token", "1:offline")
    spec = importlib.util.spec_from_file_location("moderator", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.bot = AsyncMock() #замена запросов к тг
    yield module
    module.file_logger.removeHandler(module.file_handler)
    module.file_logger_adm.removeHandler(module.file_handler_adm)
    module.file_handler.close()
    module.file_handler_adm.close()


def test_authors(app):
    check = app.check_spam
    assert check(-1, 1, 11, "привет", 0) == []
    assert check(-1, 1, 12, "привет", 1) == []
    assert check(-1, 2, 13, "привет", 2) == []
    assert check(-2, 3, 14, "привет", 3) == [] #другая группа
    assert check(-1, 3, 15, "ПРИВЕТ!!!", 4) == [11, 12, 13, 15]


def test_hour(app):
    check = app.check_spam
    assert check(-1, 1, 11, "тест", 0) == []
    assert check(-1, 2, 12, "тест", 1) == []
    assert check(-1, 3, 13, "тест", 3600) == [] #первому соо уже час
    assert check(-1, 4, 14, "тест", 3600) == [12, 13, 14]


def test_threshold(app):
    a = "1 2 3 4 5 6"
    b = "1 2 3 4 5 6 7"
    assert textcore.jaccard(a, b) == 0.8
    app.check_spam(-1, 1, 11, a, 0)
    app.check_spam(-1, 2, 12, a, 1)
    assert app.check_spam(-1, 3, 13, b, 2) == [] #нужно строго больше 0.8


@pytest.mark.parametrize("action", ["delete", "keep"])
def test_buttons(app, action):
    async def run():
        member = app.bot.get_chat_member.return_value
        member.status = "member"
        chat = SimpleNamespace(type="private", id=88)
        msg = SimpleNamespace(chat=chat, from_user=SimpleNamespace(id=88), answer=AsyncMock())
        cmd = app.CommandObject(command="start", args="-100")
        await app.cmd_start(msg, cmd)
        assert not app.spam_admins #обычный юзер не может подключить уведомления
        member.status = "administrator"
        app.bot.get_chat.return_value = SimpleNamespace(type="supergroup", title="Тест")
        await app.cmd_start(msg, cmd)
        assert app.spam_admins == {-100: 88}

        async def get_member(chat_id, user_id):
            return member if user_id == 88 else SimpleNamespace(status="member")

        app.bot.get_chat_member.side_effect = get_member
        msg.chat = SimpleNamespace(id=-100, title="Тест")
        msg.sender_chat = None
        msg.text = "проверка рассылки"
        for i in range(1, 6):
            msg.from_user = SimpleNamespace(id=i)
            msg.message_id = i
            await app.moderate_group_messages(msg)

        app.bot.send_message.assert_awaited_once()
        report = app.bot.send_message.await_args.kwargs
        assert report["chat_id"] == 88
        buttons = report["reply_markup"].inline_keyboard[0]
        data = next(b.callback_data for b in buttons if b.callback_data.startswith(f"spam:{action}:"))
        callback = SimpleNamespace(data=data, from_user=SimpleNamespace(id=77), answer=AsyncMock(), message=None)
        await app.spam_decision(callback) #чужая кнопка
        callback.from_user.id = 88
        member.status = "member"
        await app.spam_decision(callback) #у админа забрали права
        assert app.spam_checks
        app.bot.delete_message.assert_not_awaited()

        member.status = "administrator"
        await app.spam_decision(callback)
        await app.spam_decision(callback) #повторное нажатие
        assert not app.spam_checks
        expected = [call(-100, i) for i in (1, 2, 3, 4, 5)] if action == "delete" else []
        assert app.bot.delete_message.await_args_list == expected

    asyncio.run(run())


def test_benchmark():
    texts = make_texts(100)
    groups = sorted(find_duplicates(texts))
    assert len(groups) == 10
    assert groups == sorted(textcore.find_duplicates(texts))


@pytest.mark.parametrize("case", ["ok", "no_user", "channel", "admin", "group", "denied", "invalid"])
def test_mute(app, case):
    async def run():
        target = SimpleNamespace(id=23, full_name="Участник", username=None, is_bot=False)
        reply = SimpleNamespace(from_user=target, sender_chat=None)
        msg = SimpleNamespace(
            chat=SimpleNamespace(id=-100, type="supergroup"),
            from_user=SimpleNamespace(id=88, full_name="Админ", username="admin"),
            reply_to_message=reply, text="/mute 5", answer=AsyncMock(), reply=AsyncMock()
        )
        app.bot.id = 1
        app.bot.get_chat_member.return_value.status = "member"
        if case == "no_user":
            reply.from_user = None
        elif case == "channel":
            reply.sender_chat = SimpleNamespace(id=-555)
        elif case == "admin":
            app.bot.get_chat_member.return_value.status = "administrator"
        elif case == "group":
            msg.chat.type = "group"
            app.bot.restrict_chat_member.side_effect = app.TelegramAPIError(
                method=None, message="method is available only in supergroups"
            )
        elif case == "denied":
            app.bot.restrict_chat_member.side_effect = app.TelegramAPIError(
                method=None, message="not enough rights"
            )
        elif case == "invalid":
            msg.text = "/mute 0"

        start = int(app.time.time())
        await app.cmd_mute(msg)
        if case == "ok":
            msg.answer.assert_awaited_once()
            app.bot.restrict_chat_member.assert_awaited_once()
            args = app.bot.restrict_chat_member.await_args.kwargs
            assert args["chat_id"] == -100 and args["user_id"] == 23
            assert args["permissions"].can_send_messages is False
            assert start + 300 <= int(args["until_date"].timestamp()) <= int(app.time.time()) + 300
        else:
            msg.answer.assert_not_awaited() #не подтверждаем мут при ошибке
            msg.reply.assert_awaited_once()
            if case in {"group", "denied"}:
                app.bot.restrict_chat_member.assert_awaited_once()
            else:
                app.bot.restrict_chat_member.assert_not_awaited()

    asyncio.run(run())
