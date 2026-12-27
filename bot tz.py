import asyncio #для обработки множества соо одновременно без лагов 
import logging #для логирования
import os #для работы с ос
import re #для поиска ссылок 
import sys #для получения пути к запущенному exe
import time #работа со временем
from collections import defaultdict #словарь для создания значения по умолчанию
from datetime import datetime, timedelta #работа с датами и интервалами времени
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from urllib.parse import urlparse #для разбора url адрессов
from aiogram import Bot, Dispatcher, types, F #бот, диспетчер событий, типы данных, магический фильтр 
from aiogram.filters import CommandStart, Command, BaseFilter #фильтры для комманд и класс для создания фильтров
from aiogram.types import ChatPermissions, BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators #описывает права пользователя
from aiogram.utils.token import TokenValidationError #ошибка формата токена
from aiogram.exceptions import TelegramUnauthorizedError #ошибка авторизации бота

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

class IsGroupAdmin(BaseFilter): #фильтр для проверки пользователя на админа или создателя
    async def __call__(self, message: types.Message) -> bool: 
        if message.chat.type not in {"group", "supergroup"}: #проверка что соо написано в группе, а не в личке
            return False
        member = await bot.get_chat_member(message.chat.id, message.from_user.id) #запрос статуса пользователя
        return member.status in {"administrator", "creator"} #возвращает статус пользователя

async def mute_user(chat_id: int, user_id: int, minutes: int): #функция мута 
    until_date = datetime.now() + timedelta(minutes=minutes) #время конца мута
    permissions = ChatPermissions(can_send_messages=False) #формирование пакета прав
    await bot.restrict_chat_member( #отправление команды на ограничение прав
        chat_id=chat_id,                
        user_id=user_id,
        permissions=permissions,         #передача id, время окончания мута и запрета прав
        until_date=until_date 
    )

@dp.message(CommandStart()) #сработает только если написать /start
async def cmd_start(message: types.Message): 
    await message.answer("На месте")

@dp.message(Command("help")) #сработает только если написать /help
async def cmd_help(message: types.Message):
    await message.answer("Я записываю все сообщения из группы")

async def unmute_user(chat_id: int, user_id: int): #функция анмута
    permissions = ChatPermissions( #создание паката, где все разрешено
        can_send_messages=True,
        can_send_audios=True,
        can_send_documents=True,
        can_send_photos=True,
        can_send_videos=True,
        can_send_other_messages=True
    )
    await bot.restrict_chat_member(chat_id=chat_id, user_id=user_id, permissions=permissions) #применение это к пользователю

def has_forbidden_links(text: str) -> bool: #функция проверки ссылок на запрещенные
    urls = re.findall(r'https?://\S+|(?:[a-z0-9-]+\.)+[a-z]{2,}\b\S*', text, re.IGNORECASE) #поиск ссылок в тексте соо

    for url in urls: #перебирает найденные ссылки
        url = url.rstrip(".,!?;:)]}»") #убирает знаки препинания в конце ссылки

        if not url.lower().startswith(("http://", "https://")): #если нет протокола
            url = "https://" + url #добавление протокола для разбора ссылки

        try:
            domain = urlparse(url).hostname #получение домена из ссылки
        except ValueError: #если ссылка некорректная
            return True

        if not domain: #если не удалось получить домен
            return True

        domain = domain.rstrip(".").lower() #убирает точку в конце и переводит в нижний регистр

        is_allowed = any(domain == allowed or domain.endswith("." + allowed) for allowed in config.allowed_domains) #проверка по белому списку

        if not is_allowed: #если домена нет в белом списке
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
    key = (message.chat.id, target.id) #id группы и юзера которому выдаем наказание
    admin = message.from_user #записывает кто отправил warn

    if target.id == bot.id:
        await message.reply("У бота неуязвимость")
        return
    
    if num > config.max_warnings-1:
            await message.reply(f"Можно выдать максимум {config.max_warnings-1} warn'а")
            return
    elif num <= 0:
            await message.reply("Нельзя выдать 0 или отрицательное число warn'ов")
            return

    if config.max_warnings - user_warnings[key] < num:
        await message.reply(f"Нельзя выдать больше максимума warn'ов\nУ {target.full_name} {user_warnings[key]}/{config.max_warnings} пред.")
        return
    
    user_warnings[key] += num
    warns = user_warnings[key] 

    if warns >= config.max_warnings: 
        await mute_user(message.chat.id, target.id, config.warn_mute_time) #отправление юзера в мут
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
    key = (message.chat.id, target.id) 
    admin = message.from_user #записывает кто снял warn

    if num > config.max_warnings-1:
        await message.reply(f"Можно снять максимум {config.max_warnings-1} warn'а")
        return
    elif num <= 0:
        await message.reply("Нельзя снять 0 или отрицательное число warn'ов")
        return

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
    
    await mute_user(message.chat.id, target.id, mins)
    await message.answer(f"Пользователь {target.full_name} заглушен на {mins} мин.")
    file_logger_adm.info(f"{admin.full_name} (@{admin.username}) заглушил {target.full_name} (@{target.username}) на {mins} мин.")

@dp.message(Command("unmute"), IsGroupAdmin()) #/unmute
async def cmd_unmute(message: types.Message):
    if not message.reply_to_message:
        await message.reply("Ответьте этой командой на сообщение нарушителя")
        return
    
    target = message.reply_to_message.from_user
    key = (message.chat.id, target.id) 
    admin = message.from_user

    if user_warnings[key] >= config.max_warnings:
        user_warnings[key] = 0
    
    await unmute_user(message.chat.id, target.id)
    await message.answer(f"Пользователь {target.full_name} размучен")      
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

    return await handler(event, data) #передача соо дальше на обработку

@dp.message(F.chat.type.in_({"group", "supergroup"})) #ловит соо в группах
async def moderate_group_messages(message: types.Message): #модерация соо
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

    if len(user_message_time[key]) > config.flood_max_messages: #сравнение списка с конфигом
        user_message_time[key].clear() #чистит список
        await mute_user(message.chat.id, user.id, config.flood_mute_time) 
        await message.answer(f"{user.full_name} слишком много сообщений. Мут на {config.flood_mute_time} мин.")
        file_logger_adm.info(f"{user.full_name} (@{user.username}) заглушен за спам на {config.flood_mute_time} мин.")
        return

    lower_text = text.lower()
    if any(word in lower_text for word in sw): #проверяет слова на запретные из переменной
        await message.delete() #удаляет соо
        user_warnings[key] += 1
        warns = user_warnings[key] #сохраняет текущее число warnов 
        if warns >= config.max_warnings:
            await mute_user(message.chat.id, user.id, config.warn_mute_time)
            user_warnings[key] = 0
            await message.answer(f"{user.full_name}, запрещенные слова. \nЛимит предупреждений исчерпан, мут на {config.warn_mute_time} мин.")
            file_logger_adm.info(f"Бот выдал {user.full_name} мут за запрещенные слова на {config.warn_mute_time}")
        else:
            await message.answer(f"{user.full_name}, запрещенные слова. \nПредупреждение: {warns}/{config.max_warnings}")
            file_logger_adm.info(f"Бот выдал {user.full_name} (@{user.username}) предупреждение {warns}/{config.max_warnings} за запрещенные слова")
        return

    if has_forbidden_links(text): #проверка на запрещенные ссылки
        await message.delete() 
        await message.answer(f"{user.full_name} запрещенные ссылки.")
        return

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
        BotCommand(command="unmute", description="(ответом на соо)")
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