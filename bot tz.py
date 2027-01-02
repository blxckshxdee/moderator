import asyncio #для обработки множества соо одновременно без лагов 
import logging #для логирования
import os #для работы с ос
import re #для поиска ссылок 
import sys #для получения пути к запущенному exe
import time #работа со временем
from datetime import datetime, timedelta
from collections import defaultdict, deque #словари со значениями по умолчанию и очередь
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from urllib.parse import urlparse #для разбора url адрессов
from aiogram import Bot, Dispatcher, types, F #бот, диспетчер событий, типы данных, магический фильтр 
from aiogram.filters import CommandStart, Command, BaseFilter #фильтры для комманд и класс для создания фильтров
from aiogram.types import ChatPermissions, BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators #описывает права пользователя
from aiogram.utils.token import TokenValidationError #ошибка формата токена
from aiogram.exceptions import TelegramUnauthorizedError #ошибка авторизации бота
from secrets import token_hex #для создания номера проверки
from aiogram.filters import CommandObject #для получения аргументов команды
from aiogram.exceptions import TelegramAPIError, TelegramMigrateToChat #ошибки запросов к тг
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup #кнопки под соо

import config 

if not getattr(sys, "frozen", False): #если бот запущен через питон
    textcore_path = Path(__file__).resolve().parent / "build" / "textcore" / "Release"
    sys.path.insert(0, str(textcore_path)) #добавление пути к библиотеке C++

import textcore #подключение своей библиотеки на C++ для анализа соо

def show_error(text: str): #функция вывода ошибок в консоль
    print(f"[ОШИБКА] {text}") #вывод текста ошибки
    input("Нажмите Enter для выхода...") #ожидание нажатия Enter
    sys.exit(1) #завершение программы с ошибкой

if not hasattr(textcore, "normalize"): #проверка подключения библиотеки C++
    show_error("Не удалось подключить textcore. Проверьте сборку библиотеки C++")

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
    words = set() #множество запрещенных слов

    for line in lines: #перебирает строки файла
        word = textcore.normalize(line) #нормализация слова через C++

        if word: #проверка что слово не пустое
            words.add(word) #добавление слова в множество

    return words #возвращение множества запрещенных слов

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
warning_locks = defaultdict(asyncio.Lock) #блокировка одновременного изменения варнов
spam_history = defaultdict(dict) #словарь соо каждой группы
spam_index = defaultdict(lambda: defaultdict(set)) #поиск соо по шинглам
spam_queue = defaultdict(deque) #очередь соо для удаления устаревших
spam_busy = defaultdict(set) #id соо уже отправленных на проверку

spam_admins = {} #словарь для хранения id группы и админа
spam_checks = {} #словарь для хранения проверок рассылок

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

async def change_permissions(chat_id: int, user_id: int, permissions: ChatPermissions, until_date=None) -> bool: #функция изменения прав юзера
    try:
        return await bot.restrict_chat_member( #отправление запроса в тг
            chat_id=chat_id,
            user_id=user_id,
            permissions=permissions,
            until_date=until_date
        )
    except TelegramAPIError as error: #если тг выдал ошибку
        file_logger_adm.warning(f"Группа {chat_id}, юзер {user_id} — {error.message}") #запись ошибки в админский лог
        return False #не удалось изменить права

async def mute_user(chat_id: int, user_id: int, minutes: int) -> bool: #функция мута
    until_date = datetime.now() + timedelta(minutes=minutes) #время конца мута
    permissions = ChatPermissions(can_send_messages=False) #формирование пакета прав

    return await change_permissions(chat_id, user_id, permissions, until_date) #изменение прав юзера

async def unmute_user(chat_id: int, user_id: int) -> bool: #функция анмута
    permissions = ChatPermissions(
        **dict.fromkeys(ChatPermissions.model_fields, True)
    ) #возвращение всех прав юзеру

    return await change_permissions(chat_id, user_id, permissions)

async def can_answer_private(user_id: int) -> bool: #проверка возможности ответа в личке
    for chat_id, admin_id in list(spam_admins.items()): #перебираем группы и админов
        if admin_id == user_id and await is_admin(chat_id, user_id): #проверка id и прав админа
            return True #можно ответить в личке

    return False #нельзя ответить в личке

@dp.message(CommandStart()) #/start
async def cmd_start(message: types.Message, command: CommandObject):
    if message.chat.type != "private": #если команду написали не в личке
        await message.answer("На месте")
        return

    if not command.args: #если команду написали без аргументов
        if await can_answer_private(message.from_user.id): #проверка возможности ответа в личке
            await message.answer("Я бот для модерации групп. Напиши /help")
        return

    if not re.fullmatch(r"-[0-9]{1,16}", command.args): #проверка формата id группы
        return

    chat_id = int(command.args) #получение id группы
    admin_id = message.from_user.id #получение id юзера

    if not await is_admin(chat_id, admin_id): #если юзер не админ группы
        return

    try:
        chat = await bot.get_chat(chat_id) #получение данных группы
    except TelegramAPIError:
        return

    if chat.type not in {"group", "supergroup"}: #проверка типа чата
        return

    spam_admins[chat_id] = admin_id #сохранение id админа для уведомлений
    await message.answer(f"Уведомления включены для группы {chat.title}")

@dp.message(Command("help")) #/help
async def cmd_help(message: types.Message, command: CommandObject):
    await message.answer(f"Я модерирую и логирую сообщения в группах. мои возможности:\n/start - Запустить/проверить бота\n/help - Покажу что умею\n<b>Админские комадны:</b>\n/warn - Выдать передупрждение участнику(максимум {config.max_warnings}, (работает ответом на сообщение пользователя))\n/unwarn - Снять предупреждение с пользователя\n/mute - Заглушить пользователя на время (работает ответом на сообщение пользователя)\n/unmute - Снять ограничение чата с пользователя(работает ответом на сообщение пользователя)\n/alerts - Включить уведомления о рассылках(для администрации)", parse_mode="HTML")

@dp.message(Command("alerts"), IsGroupAdmin()) #/alerts
async def cmd_alerts(message: types.Message):
    me = await bot.get_me() #получение данных бота
    link = f"https://t.me/{me.username}?start={message.chat.id}" #создание ссылки на бота с id группы

    await message.answer(f"Для уведомлений открой ссылку и нажми Старт\n{link}")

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

def check_spam(chat_id: int, user_id: int, message_id: int, text: str, now: float) -> list[int]:
    history = spam_history[chat_id] #история соо группы
    index = spam_index[chat_id] #индекс шинглов группы
    queue = spam_queue[chat_id] #очередь соо группы

    while queue and now - queue[0][0] >= config.spam_window:
        _, old_id = queue.popleft() #удаление первого элемента очереди
        old = history.pop(old_id) #удаление старого соо

        spam_busy[chat_id].discard(old_id)

        for key in old[3]: #перебираем шинглы старого соо
            index[key].discard(old_id)

            if not index[key]:
                del index[key] #удаление пустого шингла

    clean = textcore.normalize(text) #нормализация соо

    if not clean or message_id in history:
        return []

    keys = textcore.shingles(text, 3) or textcore.shingles(text, 1)

    if not keys:
        keys = {clean}

    history[message_id] = (now, user_id, text, keys) #сохранение соо
    queue.append((now, message_id)) #добавление соо в очередь

    candidates = set() #множество кандидатов для сравнения

    for key in keys:
        index[key].add(message_id)
        candidates.update(index[key])

    for check in spam_checks.values(): #перебираем активные проверки
        group_id, admin_id, ids, created, _, example = check #распаковка данных проверки

        if group_id != chat_id or spam_admins.get(chat_id) != admin_id:
            continue #пропуск другой группы или другого получателя

        if now - created >= config.spam_window:
            continue #пропуск устаревшей проверки

        if textcore.jaccard(text, example) > config.spam_threshold:
            ids.append(message_id) #добавление нового соо в проверку
            spam_busy[chat_id].add(message_id) #помечаем соо уже проверяемым
            return [] #не создаем повторное уведомление

    authors = set() #уникальные авторы
    message_ids = [] #id похожих соо

    for msg_id in sorted(candidates):
        if msg_id in spam_busy[chat_id]:
            continue #если соо уже отправлено на проверку

        _, author_id, old_text, old_keys = history[msg_id]

        if min(len(keys), len(old_keys)) <= config.spam_threshold * max(len(keys), len(old_keys)):
            continue #если максимальная похожесть недостаточна

        if textcore.jaccard(text, old_text) > config.spam_threshold:
            authors.add(author_id)
            message_ids.append(msg_id)

    if len(authors) >= config.spam_min_users:
        return message_ids

    return []

async def send_spam(message: types.Message, spam_ids: list[int], text: str): #отправка уведомления о рассылке
    chat_id = message.chat.id #получение id группы
    admin_id = spam_admins.get(chat_id) #получение id админа

    if admin_id is None: #если админ не включил уведомления
        return

    history = spam_history[chat_id] #получение истории группы
    authors = {history[i][1] for i in spam_ids} #получение уникальных авторов
    spam_busy[chat_id].update(spam_ids) #помечаем соо отправленными на проверку

    check_id = token_hex(8) #создание уникального номера проверки

    keyboard = InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="Удалить", callback_data=f"spam:delete:{check_id}"),
        InlineKeyboardButton(text="Оставить", callback_data=f"spam:keep:{check_id}")
    ]])

    report = (
        f"Возможная спам-рассылка\n"
        f"Группа — {message.chat.title} ({chat_id})\n"
        f"На момент обнаружения — {len(spam_ids)} сообщений\n"
        "Кнопки учитывают и новые похожие сообщения до закрытия проверки.\n"
        f"Авторов — {len(authors)}\n"
        f"Пример сообщения\n{text[:500]}"
    )

    spam_checks[check_id] = (chat_id, admin_id, spam_ids, time.time(), message.chat.title, text) #сохранение данных проверки


    sent = False #отправлено ли уведомление

    try:
        if not await is_admin(chat_id, admin_id): #повторная проверка прав админа
            return

        if spam_admins.get(chat_id) != admin_id: #если получатель уведомлений изменился
            return

        await bot.send_message(
            chat_id=admin_id,
            text=report,
            reply_markup=keyboard,
            disable_web_page_preview=True
        )

        sent = True #уведомление успешно отправлено

    except TelegramAPIError as error:
        file_logger_adm.warning(f"Ошибка уведомления группы {chat_id} — {type(error).__name__}")

    finally:
        if not sent:
            spam_checks.pop(check_id, None) #удаление неотправленной проверки
            spam_busy[chat_id].difference_update(spam_ids) #снятие отметки с соо

@dp.callback_query(F.data.startswith("spam:")) #обработка кнопок рассылки
async def spam_decision(callback: types.CallbackQuery):
    parts = callback.data.split(":") #разделение данных кнопки

    if len(parts) != 3 or parts[1] not in {"delete", "keep"}:
        await callback.answer("Неверная кнопка")
        return

    _, action, check_id = parts #получение действия и номера проверки

    check = spam_checks.get(check_id) #получение данных проверки

    if check is None: #если проверка не найдена
        await callback.answer("Проверка уже закрыта или устарела")
        return

    chat_id, admin_id, spam_ids, created, chat_title, _ = check #распаковка данных проверки

    if callback.from_user.id != admin_id: #если кнопку нажал другой юзер
        await callback.answer("Нет доступа")
        return

    if not await is_admin(chat_id, admin_id) or spam_admins.get(chat_id) != admin_id:
        await callback.answer("Нет прав на эту проверку")
        return

    if time.time() - created >= config.spam_window:
        spam_checks.pop(check_id, None)
        await callback.answer("Время проверки истекло")
        return

    if spam_checks.pop(check_id, None) is None: #защита от повторного нажатия
        await callback.answer("Уже обработано")
        return

    try:
        await callback.answer("Решение принято")
    except TelegramAPIError:
        pass #если ответ на кнопку уже устарел

    if action == "keep": #если админ решил оставить соо
        result = f"Оставлено сообщений — {len(spam_ids)}"

    else:
        deleted = 0 #кол-во успешно удаленных соо

        for msg_id in spam_ids: #перебираем id соо рассылки
            try:
                if await bot.delete_message(chat_id, msg_id): #удаление соо из группы
                    deleted += 1

            except TelegramAPIError:
                file_logger_adm.warning(f"Не удалось удалить соо {msg_id} в группе {chat_id}")

        result = f"Удалено сообщений — {deleted} из {len(spam_ids)}"

    file_logger_adm.info(f"Группа {chat_id}, админ {admin_id}, проверка {check_id}. {result}")

    if isinstance(callback.message, types.Message):
        try:
            await callback.message.edit_text(f"Группа — {chat_title}\n{result}")
        except TelegramAPIError:
            file_logger_adm.warning(f"Не удалось обновить проверку {check_id}")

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
    target = message.reply_to_message.from_user #получение нарушителя

    if not target or message.reply_to_message.sender_chat or target.is_bot:
        await message.reply("Ответьте на сообщение обычного участника")
        return

    try:
        member = await bot.get_chat_member(message.chat.id, target.id) #получение статуса юзера

    except TelegramAPIError:
        await message.reply("Не удалось проверить участника")
        return

    if member.status != "member" and not (member.status == "restricted" and member.is_member):
        await message.reply("Варн можно выдать только обычному участнику группы")
        return

    key = (message.chat.id, target.id) #id группы и нарушителя
    admin = message.from_user #кто выдал варн
    
    if num > config.max_warnings-1:
            await message.reply(f"Можно выдать максимум {config.max_warnings-1} warn'а")
            return
    elif num <= 0:
            await message.reply("Нельзя выдать 0 или отрицательное число warn'ов")
            return
    
    async with warning_locks[key]: #блокировка изменения варнов юзера

        if config.max_warnings - user_warnings[key] < num:
            await message.reply(f"Нельзя выдать больше максимума warn'ов\nУ {target.full_name} {user_warnings[key]}/{config.max_warnings} пред.")
            return
        
        warns = user_warnings[key] + num #расчет нового кол-ва варнов

        if warns >= config.max_warnings: #проверка достижения лимита
            if not await mute_user(message.chat.id, target.id, config.warn_mute_time): #если не удалось выдать мут
                await message.reply("Не удалось выдать мут. Предупреждения остались прежними.")
                return

            user_warnings[key] = 0 #обнуление варнов
            await message.answer(f"{admin.full_name} выдал пользователю {target.full_name} {warns}/{config.max_warnings} предупреждений \nОтправлен в мут на {config.warn_mute_time} мин.") #соо в чат
            file_logger_adm.info(f"{admin.full_name} (@{admin.username}) выдал {target.full_name} (@{target.username}) {num} предупреждений {warns}/{config.max_warnings} и заглушил на {config.warn_mute_time}") #запись в админский лог

        else:
            user_warnings[key] = warns #сохранение нового кол-ва варнов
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
    if not target or message.reply_to_message.sender_chat:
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

    async with warning_locks[key]: #блокировка изменения варнов юзера

        if user_warnings[key] < num:
            await message.reply(f"Нельзя снять больше, чем имеет пользователь\nУ {target.full_name} {user_warnings[key]}/{config.max_warnings} пред.")
            return
        
        user_warnings[key] = user_warnings[key] - num #вычитаение варнов
        warns = user_warnings[key]
        await message.answer(f"{admin.full_name} снял {target.full_name} {num} пред. \n{target.full_name} имеет {warns}/{config.max_warnings} предупреждений") #соо в чат
        file_logger_adm.info(f"{admin.full_name} (@{admin.username}) снял {target.full_name} (@{target.username}) {num} пред. | {warns}/{config.max_warnings}") #запись в админский лог

@dp.message(Command("mute"), IsGroupAdmin())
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

    if not await mute_user(message.chat.id, target.id, mins): #если не удалось выдать мут
        await message.reply("Не удалось выдать мут. Проверьте права бота и тип группы.")
        return #прекращение выполнения команды
    
    await message.answer(f"Пользователь {target.full_name} заглушен на {mins} мин.")
    file_logger_adm.info(f"{admin.full_name} (@{admin.username}) заглушил {target.full_name} (@{target.username}) на {mins} мин.")

@dp.message(Command("unmute"), IsGroupAdmin()) #/unmute
async def cmd_unmute(message: types.Message):
    if not message.reply_to_message:
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return
    
    target = message.reply_to_message.from_user

    if not target or message.reply_to_message.sender_chat:
        await message.reply("Ответьте на сообщение обычного участника")
        return

    admin = message.from_user

    if not await unmute_user(message.chat.id, target.id): #если не удалось снять мут
        await message.reply("Не удалось снять мут. Проверьте права бота и тип группы.")
        return #прекращение выполнения команды

    await message.answer(f"Пользователь {target.full_name} размучен")   
    file_logger_adm.info(f"{admin.full_name} (@{admin.username}) размутил {target.full_name} (@{target.username})")

@dp.message.outer_middleware() #срабатывает до проверки фильтров
async def log_group_messages(handler, event: types.Message, data):
    if event.chat.type in {"group", "supergroup"}:
        user = event.from_user #получение отправителя соо

        if event.sender_chat:
            author = f"{event.sender_chat.title} (ID: {event.sender_chat.id})"

        elif user:
            author = f"{user.full_name} (@{user.username})" if user.username else f"{user.full_name} (ID: {user.id})"

        else:
            author = "no author"

        text = event.text or event.caption or "[медиа/стикер/без текста]"
        file_logger.info(f"{author} | '{text}'") #запись соо в лог

        if event.migrate_to_chat_id or event.migrate_from_chat_id:
            return #пропуск служебного соо

        try:
            if await moderate_group_messages(event):
                return #прекращение обработки при нарушении

            return await handler(event, data)

        except TelegramMigrateToChat as error:
            file_logger_adm.info(f"Смена id группы {event.chat.id} → {error.migrate_to_chat_id}")
            return

    return await handler(event, data)

async def moderate_group_messages(message: types.Message): #модерация соо
    if message.sender_chat: #если соо отправлено от имени чата
        if message.sender_chat.id == message.chat.id:
            return #пропуск анонимного админа группы

        text = message.text or message.caption or ""
        entities = message.entities or message.caption_entities

        clean_text = textcore.normalize(text) #нормализация соо

        if any(word in clean_text for word in sw) or has_forbidden_links(text, entities):
            await message.delete() #удаление соо с нарушением
            return True

        return #каналу не выдаем варны и муты
    
    user = message.from_user #получение отправителя соо

    if not user: #если не удалось получить юзера
        return

    key = (message.chat.id, user.id) #уникальная пара из id группы и юзера

    text = message.text or message.caption or "" #получение текста соо

    member = await bot.get_chat_member(message.chat.id, user.id) #получение статуса юзера

    if member.status in {"administrator", "creator"}: #если админ или создатель
        return #пропускает модерацию

    now = time.time()
    user_message_time[key] = [t for t in user_message_time[key] if now - t <= config.flood_time_window] #разница с временем меньше или равна окну антифлуда
    user_message_time[key].append(now) #добавление в список время соо

    if len(user_message_time[key]) > config.flood_max_messages: #проверка превышения лимита соо
        user_message_time[key].clear() #чистит список

        if not await mute_user(message.chat.id, user.id, config.flood_mute_time): #если не удалось выдать мут
            await message.answer("Обнаружен флуд. Не удалось выдать мут.")
            return True #обнаружено нарушение
        await message.answer(f"{user.full_name} слишком много сообщений. Мут на {config.flood_mute_time} мин.")
        file_logger_adm.info(f"{user.full_name} (@{user.username}) заглушен за спам на {config.flood_mute_time} мин.")
        return True #обнаружен флуд

    clean_text = textcore.normalize(text) #нормализация соо через C++
    if any(word in clean_text for word in sw): #проверка запрещенных слов
        await message.delete() #удаление соо

        async with warning_locks[key]: #блокировка изменения варнов
            warns = user_warnings[key] + 1 #расчет нового кол-ва варнов

            if warns >= config.max_warnings:
                if not await mute_user(message.chat.id, user.id, config.warn_mute_time):
                    await message.answer("Сообщение удалено. Не удалось выдать мут.")
                    return True

                user_warnings[key] = 0 #обнуление варнов

                await message.answer(f"{user.full_name}, запрещенные слова. \nЛимит предупреждений исчерпан, мут на {config.warn_mute_time} мин.")

                file_logger_adm.info(f"Бот выдал {user.full_name} мут за запрещенные слова на {config.warn_mute_time}")

            else:
                user_warnings[key] = warns #сохранение варнов

                await message.answer(f"{user.full_name}, запрещенные слова. \nПредупреждение: {warns}/{config.max_warnings}")

                file_logger_adm.info(f"Бот выдал {user.full_name} (@{user.username}) предупреждение {warns}/{config.max_warnings} за запрещенные слова")

        return True

    entities = getattr(message, "entities", None) or getattr(message, "caption_entities", None) #получение данных о ссылках

    if has_forbidden_links(text, entities): #проверка запрещенных ссылок
        await message.delete()
        await message.answer(f"{user.full_name} запрещенные ссылки.")
        return True

    for check_id, check in list(spam_checks.items()): #перебираем все незавершенные проверки
        if now - check[3] >= config.spam_window: #если с момента проверки прошел час
            spam_checks.pop(check_id, None) #удаление устаревшей проверки

    spam_ids = check_spam(message.chat.id, user.id, message.message_id, text, now) #проверка соо на рассылку

    if spam_ids: #если обнаружена возможная рассылка
        print(f"[SPAM] Группа {message.chat.id}, ID сообщений {spam_ids}")
        await send_spam(message, spam_ids, text) #отправка уведомления админу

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
        BotCommand(command="alerts", description="включить уведомления о рассылках")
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
