import asyncio #для обработки множества соо одновременно без лагов
import logging #для логирования
import os #для работы с ос
import re #для поиска ссылок
import sys #для получения пути к запущенному exe
import time #работа со временем
from collections import defaultdict #словарь со значением по умолчанию
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from urllib.parse import urlparse #для разбора url адрессов
from aiogram import Bot, Dispatcher, types, F #бот, диспетчер событий, типы данных, магический фильтр
from aiogram.filters import CommandStart, Command, BaseFilter #фильтры для комманд и класс для создания фильтров
from aiogram.types import ChatPermissions, BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators #описывает права пользователя
from aiogram.utils.token import TokenValidationError #ошибка формата токена
from aiogram.exceptions import TelegramUnauthorizedError #ошибка авторизации бота
from aiogram.exceptions import TelegramAPIError, TelegramMigrateToChat #ошибки запросов к тг

import config

def show_error(text: str): #функция вывода ошибок в консоль
    print(f"[ОШИБКА] {text}") #вывод текста ошибки
    input("Нажмите Enter для выхода...") #ожидание нажатия Enter
    sys.exit(1) #завершение программы с ошибкой

if getattr(sys, "frozen", False): #если запустили собранного бота
    BASE_DIR = Path(sys.executable).parent #папка с Moderator.exe
else:
    BASE_DIR = Path(__file__).parent #папка с файлом бота при запуске через питон

env_path = BASE_DIR / ".env" #путь к файлу с токеном

if not env_path.exists(): #проверка наличия файла
    show_error("Не найден файл .env рядом с ботом")

print("[OK] Файл .env найден")

load_dotenv(dotenv_path=env_path) #загрузка данных из .env

TOKEN = os.getenv("bot_token", "").strip() #получение токена и удаление лишних пробелов

if not TOKEN: #если токен не указан
    show_error("Не найден токен бота. Заполните bot_token в файле .env")

print("[OK] Токен загружен")

sw_path = BASE_DIR / "stopwords.txt" #поиск файла с запретными словами
if not sw_path.exists():
    sw_path.write_text("", encoding="utf-8") #создает если такого нет

def load_sw() -> set[str]: #функция запретных слов
    lines = sw_path.read_text(encoding="utf-8").splitlines() #разбивает по строкам
    return {line.strip().lower() for line in lines if line.strip()} #возвращает множество слов, игнорируя пустые строки

sw = load_sw() #загрузка слов в переменную

file_logger = logging.getLogger("groupmessage") #создание объекта логгера
file_logger.setLevel(logging.INFO) #ставится уровень инфо
log_path = BASE_DIR / "message.log" #путь к логам соо
file_handler = logging.FileHandler(log_path, encoding="utf-8") #создание обработчика
file_handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", datefmt = "%H:%M:%S %d.%m.%Y")) #создание формата строки
file_logger.addHandler(file_handler) #прикрепление настройки файла к логгеру

file_logger_adm = logging.getLogger("adminlogs") #создание объекта логгера
file_logger_adm.setLevel(logging.INFO) #ставится уровень инфо
log_path_adm = BASE_DIR / "admin.log" #путь к логам админов
file_handler_adm = logging.FileHandler(log_path_adm, encoding="utf-8") #создание обработчика
file_handler_adm.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", datefmt = "%H:%M:%S %d.%m.%Y")) #создание формата строки
file_logger_adm.addHandler(file_handler_adm) #прикрепление настройки файла к логгеру

try:
    bot = Bot(token=TOKEN) #создание бота
except TokenValidationError:
    show_error("Неверный формат токена. Проверьте файл .env")

dp = Dispatcher() #диспетчер бота

user_message_time = defaultdict(list) #словарь для отслеживания флуда
user_warnings = defaultdict(int) #словарь для варнов
warning_locks = defaultdict(asyncio.Lock) #отдельная блокировка для каждой пары группа и юзер
admin_groups = defaultdict(set) #группы в которых юзер писал как админ
started_admins = set() #админы которые нажали /start в личке

class IsGroupAdmin(BaseFilter): #фильтр для проверки пользователя на админа или создателя
    async def __call__(self, message: types.Message) -> bool:
        if message.chat.type not in {"group", "supergroup"}: #проверка что соо написано в группе, а не в личке
            return False
        if not message.from_user or message.sender_chat:
            return False
        return await is_admin(message.chat.id, message.from_user.id) #проверка прав отправителя

async def is_admin(chat_id: int, user_id: int) -> bool: #проверка на админа по id группы и юзера
    try:
        member = await bot.get_chat_member(chat_id, user_id) #получение статуса юзера
    except TelegramAPIError:
        return False #если не удалось проверить права

    return member.status in {"administrator", "creator"} #проверка статуса юзера

async def change_permissions(message: types.Message, user_id: int, permissions: ChatPermissions, until_date=None) -> bool:
    try:
        return await bot.restrict_chat_member( #отправляем запрос в тг
            chat_id=message.chat.id,
            user_id=user_id,
            permissions=permissions,
            until_date=until_date
        )
    except TelegramAPIError as error:
        if isinstance(error, TelegramMigrateToChat):
            return False #не отправляем соо в старую группу
        file_logger_adm.warning(f"Группа {message.chat.id}, юзер {user_id} — {error.message}")
        if "only in supergroups" in error.message.lower():
            text = "Telegram разрешает выдавать и снимать мут только в супергруппах."
        else:
            text = "Не удалось подтвердить изменение прав участника. Проверьте права бота и admin.log."

        try:
            await message.answer(text)
        except TelegramAPIError as reply_error:
            file_logger_adm.warning(f"Ошибка ответа в группе {message.chat.id} — {reply_error.message}")
        return False #не подтверждаем мут если тг вернул ошибку

async def mute_user(message: types.Message, user_id: int, minutes: int) -> bool: #функция мута
    until_date = int(time.time()) + minutes * 60 #время конца мута в секундах
    permissions = ChatPermissions(can_send_messages=False) #формирование пакета прав
    return await change_permissions(message, user_id, permissions, until_date)

async def can_answer_private(user_id: int) -> bool: #проверка прав админа для ответа в личке
    for chat_id in list(admin_groups.get(user_id, ())):
        if await is_admin(chat_id, user_id):
            return True
    return False

@dp.message(CommandStart()) #/start
async def cmd_start(message: types.Message):
    if message.chat.type in {"group", "supergroup"}: #если команду написали в группе
        await message.answer("На месте")
        return

    if message.chat.type == "private" and await can_answer_private(message.from_user.id):
        started_admins.add(message.from_user.id) #админ сам запустил бота в личке
        await message.answer("Я бот для логирования и модерирования чатов. Напиши /help, и я расскажу, что умею.")

@dp.message(Command("help")) #/help
async def cmd_help(message: types.Message):
    if message.chat.type == "private":
        user_id = message.from_user.id
        if user_id not in started_admins or not await can_answer_private(user_id):
            return
    elif message.chat.type not in {"group", "supergroup"}:
        return

    await message.answer(
        "Я модерирую и логирую сообщения в группах. Проверяю стоп-слова, ссылки и флуд.\n\n"
        "/start — запустить или проверить бота\n"
        "/help — покажу, что умею\n\n"
        "<b>Админские команды</b>\n"
        "Отправляй команду в ответ на сообщение участника.\n\n"
        "/warn — выдать предупреждение\n"
        "/unwarn — снять предупреждение\n"
        "/mute 5 — заглушить участника на 5 минут. Вместо 5 укажи своё время в минутах\n"
        "/unmute — снять ограничение\n\n"
        f"При {config.max_warnings} предупреждениях бот выдаёт мут на {config.warn_mute_time} мин.",
        parse_mode="HTML"
    )

async def unmute_user(message: types.Message, user_id: int) -> bool: #функция анмута
    permissions = ChatPermissions(**dict.fromkeys(ChatPermissions.model_fields, True)) #снятие всех индивидуальных ограничений
    return await change_permissions(message, user_id, permissions)

link_pattern = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|(?<![@\w.-])(?:[\w-]+\.)+[a-zа-яё]{2,}\b)[^\s<>,;]*",
    re.IGNORECASE
) #шаблон поиска ссылок в тексте


def has_forbidden_links(text: str, entities=None) -> bool: #проверка ссылок в соо
    urls = [] #список найденных ссылок

    for entity in entities or []: #перебираем объекты форматирования соо
        if entity.type == "text_link" and entity.url:
            urls.append(entity.url) #получение скрытой ссылки

        elif entity.type == "url":
            urls.append(entity.extract_from(text)) #получение обычной ссылки

    for match in link_pattern.finditer(text): #дополнительный поиск ссылок
        urls.append(match.group().rstrip(".,!?:)]}»"))

    for url in urls: #перебираем найденные ссылки
        if "\\" in url or any(c.isspace() for c in url):
            return True

        if "://" not in url:
            url = "https://" + url

        try:
            parsed = urlparse(url) #разбор ссылки
            domain = (parsed.hostname or "").lower().rstrip(".") #получение домена
            port = parsed.port #получение порта

        except ValueError:
            return True

        if parsed.scheme not in {"http", "https"} or not domain:
            return True

        if parsed.username is not None or port == 0:
            return True

        if not any(domain == d or domain.endswith("." + d) for d in config.allowed_domains):
            return True

    return False #если запрещенных ссылок нет

@dp.message(Command("warn"), IsGroupAdmin()) #/warn
async def cmd_warn(message: types.Message):
    if not message.reply_to_message: #проверка на соо ответ
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return

    args = (message.text or "").split() #разделение соо для нахождения числа
    try:
        num = int(args[1]) if len(args) > 1 else 1 #получение количества варнов
    except ValueError: #если вместо числа текст
        await message.reply("Укажите количество предупреждений числом")
        return
    target = message.reply_to_message.from_user #записывает юзера, кому выдают warn
    if not target or message.reply_to_message.sender_chat or target.is_bot:
        await message.reply("Ответьте на сообщение обычного участника")
        return

    key = (message.chat.id, target.id) #id группы и юзера которому выдаем наказание
    admin = message.from_user #записывает кто отправил warn

    member = await bot.get_chat_member(message.chat.id, target.id)
    if member.status in {"administrator", "creator"}:
        await message.reply("Нельзя выдать предупреждение админу или владельцу")
        return

    if num > config.max_warnings-1:
            await message.reply(f"Можно выдать максимум {config.max_warnings-1} warn'а")
            return
    elif num <= 0:
            await message.reply("Нельзя выдать 0 или отрицательное число warn'ов")
            return

    async with warning_locks[key]: #обновляем варны одного юзера по очереди
        if config.max_warnings - user_warnings[key] < num:
            await message.reply(f"Нельзя выдать больше максимума warn'ов\nУ {target.full_name} {user_warnings[key]}/{config.max_warnings} пред.")
            return

        user_warnings[key] += num
        warns = user_warnings[key]

        if warns >= config.max_warnings:
            if not await mute_user(message, target.id, config.warn_mute_time):
                user_warnings[key] -= num #возвращаем прежнее кол-во варнов если мут не выдан
                return
            user_warnings[key] = 0 #обнуление варнов
            await message.answer(f"{admin.full_name} выдал пользователю {target.full_name} {warns}/{config.max_warnings} предупреждений \nОтправлен в мут на {config.warn_mute_time} мин.") #соо в чат
            file_logger_adm.info(f"{admin.full_name} (@{admin.username}) выдал {target.full_name} (@{target.username}) {num} предупреждений {warns}/{config.max_warnings} и заглушил на {config.warn_mute_time}") #запись в админский лог

        else:
            await message.answer(f"{admin.full_name} выдал пользователю {target.full_name} {num} пред.\n{target.full_name} имеет {warns}/{config.max_warnings} предупреждений")
            file_logger_adm.info(f"{admin.full_name} (@{admin.username}) выдал {target.full_name} (@{target.username}) пред. {warns}/{config.max_warnings}")

@dp.message(Command("unwarn"), IsGroupAdmin()) #/unwarn
async def cmd_unwarn(message: types.Message):
    if not message.reply_to_message: #проверка на соо ответ
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return

    args = (message.text or "").split() #разделение соо для нахождения числа
    try:
        num = int(args[1]) if len(args) > 1 else 1 #получение количества варнов
    except ValueError: #если вместо числа текст
        await message.reply("Укажите количество предупреждений числом")
        return

    target = message.reply_to_message.from_user #записывает юзера, кому снимают warn
    if not target or message.reply_to_message.sender_chat or target.is_bot:
        await message.reply("Ответьте на сообщение обычного участника")
        return
    key = (message.chat.id, target.id)
    admin = message.from_user #записывает кто снял warn

    if num > config.max_warnings-1:
        await message.reply(f"Можно снять максимум {config.max_warnings-1} warn'а")
        return
    elif num <= 0:
        await message.reply("Нельзя снять 0 или отрицательное число warn'ов")
        return

    async with warning_locks[key]: #обновляем варны одного юзера по очереди
        if user_warnings[key] < num:
            await message.reply(f"Нельзя снять больше, чем имеет пользователь\nУ {target.full_name} {user_warnings[key]}/{config.max_warnings} пред.")
            return

        user_warnings[key] = user_warnings[key] - num #вычитаение варнов
        warns = user_warnings[key]
        await message.answer(f"{admin.full_name} снял {target.full_name} {num} пред. \n{target.full_name} имеет {warns}/{config.max_warnings} предупреждений") #соо в чат
        file_logger_adm.info(f"{admin.full_name} (@{admin.username}) снял {target.full_name} (@{target.username}) {num} пред. | {warns}/{config.max_warnings}") #запись в админский лог

@dp.message(Command("mute"), IsGroupAdmin()) #/mute
async def cmd_mute(message: types.Message):
    if not message.reply_to_message:
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return

    args = (message.text or "").split() #разделение соо для нахождения числа
    try:
        mins = int(args[1]) if len(args) > 1 else config.flood_mute_time #получение времени мута
    except ValueError:
        await message.reply("Укажите время мута числом")
        return

    if mins <= 0 or mins > 527040: #проверка допустимого времени мута
        await message.reply("Укажите время мута от 1 до 527040 минут")
        return

    admin = message.from_user
    target = message.reply_to_message.from_user

    if not target or message.reply_to_message.sender_chat or target.is_bot:
        await message.reply("Ответьте на сообщение обычного участника")
        return

    member = await bot.get_chat_member(message.chat.id, target.id)

    if member.status in {"administrator", "creator"}:
        await message.reply("Нельзя выдать мут админу или владельцу")
        return

    if not await mute_user(message, target.id, mins):
        return
    await message.answer(f"Пользователь {target.full_name} заглушен на {mins} мин.")
    file_logger_adm.info(f"{admin.full_name} (@{admin.username}) заглушил {target.full_name} (@{target.username}) на {mins} мин.")

@dp.message(Command("unmute"), IsGroupAdmin()) #/unmute
async def cmd_unmute(message: types.Message):
    if not message.reply_to_message:
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return

    target = message.reply_to_message.from_user

    if not target or message.reply_to_message.sender_chat or target.is_bot:
        await message.reply("Ответьте на сообщение обычного участника")
        return

    admin = message.from_user

    member = await bot.get_chat_member(message.chat.id, target.id)
    if member.status in {"administrator", "creator"}:
        await message.reply("Нельзя изменить права админа или владельца")
        return

    if not await unmute_user(message, target.id):
        return

    await message.answer(f"С пользователя {target.full_name} снят мут")
    file_logger_adm.info(f"{admin.full_name} (@{admin.username}) размутил {target.full_name} (@{target.username})")

@dp.message.outer_middleware() #срабатывает до проверки фильтров
async def log_group_messages(handler, event: types.Message, data):
    if event.chat.type in {"group", "supergroup"}:
        user = event.from_user #получение отправителя соо

        if user:
            author = f"{user.full_name} (@{user.username})" if user.username else f"{user.full_name} (ID: {user.id})"
        else:
            author = "no author"

        text = event.text or event.caption or "[медиа/стикер/без текста]"
        file_logger.info(f"{author} | '{text}'") #запись соо в лог

        if event.migrate_to_chat_id or event.migrate_from_chat_id:
            return #пропуск служебного соо о смене группы

        try:
            if await moderate_group_messages(event): #проверка соо до выполнения команд
                return

            return await handler(event, data) #передача соо дальше
        except TelegramMigrateToChat as error:
            file_logger_adm.info(f"Смена id группы {event.chat.id} → {error.migrate_to_chat_id}")
        except TelegramAPIError as error:
            file_logger_adm.warning(f"Ошибка тг в группе {event.chat.id} — {error.message}")
        return #не выполняем команду повторно после ошибки

    return await handler(event, data)

async def moderate_group_messages(message: types.Message): #модерация соо
    user = message.from_user #получение отправителя соо

    text = message.text or message.caption or "" #получение текста соо

    if message.sender_chat: #проверка соо от имени чата без варнов фиктивному юзеру
        if message.sender_chat.id == message.chat.id:
            return #анонимный админ своей группы
        clean = text.lower()
        entities = message.entities or message.caption_entities
        if any(word in clean for word in sw) or has_forbidden_links(text, entities):
            await message.delete()
            return True
        return

    if not user or getattr(user, "is_bot", False):
        return

    key = (message.chat.id, user.id) #уникальная пара из id группы и юзера

    member = await bot.get_chat_member(message.chat.id, user.id) #получение статуса юзера

    if member.status in {"administrator", "creator"}: #если админ или создатель
        admin_groups[user.id].add(message.chat.id) #запоминаем группу для проверки прав в личке
        return #пропускает модерацию

    now = time.time()
    user_message_time[key] = [t for t in user_message_time[key] if now - t <= config.flood_time_window] #разница с временем меньше или равна окну антифлуда
    user_message_time[key].append(now) #добавление в список время соо

    if len(user_message_time[key]) > config.flood_max_messages: #сравнение списка с конфигом
        user_message_time[key].clear() #чистит список
        if not await mute_user(message, user.id, config.flood_mute_time):
            return True
        await message.answer(f"{user.full_name} слишком много сообщений. Мут на {config.flood_mute_time} мин.")
        file_logger_adm.info(f"{user.full_name} (@{user.username}) заглушен за спам на {config.flood_mute_time} мин.")
        return True #обнаружен флуд

    lower_text = text.lower()
    if any(word in lower_text for word in sw): #проверяет слова на запретные из переменной
        await message.delete() #удаляет соо
        async with warning_locks[key]: #обновляем варны одного юзера по очереди
            user_warnings[key] += 1
            warns = user_warnings[key] #сохраняет текущее число warnов
            if warns >= config.max_warnings:
                if not await mute_user(message, user.id, config.warn_mute_time):
                    user_warnings[key] -= 1 #оставляем возможность повторить мут при следующем нарушении
                    return True
                user_warnings[key] = 0
                await message.answer(f"{user.full_name}, запрещенные слова. \nЛимит предупреждений исчерпан, мут на {config.warn_mute_time} мин.")
                file_logger_adm.info(f"Бот выдал {user.full_name} мут за запрещенные слова на {config.warn_mute_time}")
            else:
                await message.answer(f"{user.full_name}, запрещенные слова. \nПредупреждение: {warns}/{config.max_warnings}")
                file_logger_adm.info(f"Бот выдал {user.full_name} (@{user.username}) предупреждение {warns}/{config.max_warnings} за запрещенные слова")

        return True

    entities = getattr(message, "entities", None) or getattr(message, "caption_entities", None) #получение данных о ссылках

    if has_forbidden_links(text, entities): #проверка запрещенных ссылок
        await message.delete()
        await message.answer(f"{user.full_name} запрещенные ссылки.")
        return True

async def set_commands():
    user_commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Покажу что могу")
    ]
    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())
    admin_commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Покажу что умею"),
        BotCommand(command="warn", description="число (ответом на соо)"),
        BotCommand(command="unwarn", description="число (ответом на соо)"),
        BotCommand(command="mute", description="время (ответом на соо)"),
        BotCommand(command="unmute", description="(ответом на соо)"),
    ]
    await bot.set_my_commands(admin_commands, scope=BotCommandScopeAllChatAdministrators())

async def main(): #обновление главной функции
    await set_commands()
    print("Запущен")
    await dp.start_polling(bot) #опрос тг на новые соо

if __name__ == "__main__":
    try:
        asyncio.run(main()) #запуск главной функции
    except TelegramUnauthorizedError:
        show_error("Токен недействителен. Получите актуальный токен у BotFather")
    except KeyboardInterrupt:
        print("[INFO] Бот остановлен")
