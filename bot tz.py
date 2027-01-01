import asyncio #для обработки множества соо одновременно без лагов
import logging #для логирования
import os #для работы с ос
import sys #для получения пути к запущенному exe
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from aiogram import Bot, Dispatcher, types #бот, диспетчер событий, типы данных
from aiogram.filters import CommandStart, Command #фильтры для комманд
from aiogram.types import BotCommand, BotCommandScopeDefault, BotCommandScopeAllChatAdministrators #команды для меню бота
from aiogram.utils.token import TokenValidationError #ошибка формата токена
from aiogram.exceptions import TelegramAPIError, TelegramMigrateToChat, TelegramUnauthorizedError #ошибка авторизации бота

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

file_logger = logging.getLogger("groupmessage") #создание объекта логгера
file_logger.setLevel(logging.INFO) #ставится уровень инфо
log_path = BASE_DIR / "message.log" #путь к логам соо
file_handler = logging.FileHandler(log_path, encoding="utf-8") #создание обработчика
file_handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", datefmt = "%H:%M:%S %d.%m.%Y")) #создание формата строки
file_logger.addHandler(file_handler) #прикрепление настройки файла к логгеру

try:
    bot = Bot(token=TOKEN) #создание бота
except TokenValidationError:
    show_error("Неверный формат токена. Проверьте файл .env")

dp = Dispatcher() #диспетчер бота

admin_groups = {} #группы в которых админ отправил /start
started_admins = set() #админы которые нажали /start в личке

async def is_admin(chat_id: int, user_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramAPIError:
        return False

    return member.status in {"administrator", "creator"}

async def can_answer_private(user_id: int) -> bool:
    for chat_id in list(admin_groups.get(user_id, ())):
        if await is_admin(chat_id, user_id):
            return True

    return False

@dp.message(CommandStart()) #/start
async def cmd_start(message: types.Message):
    if message.chat.type in {"group", "supergroup"}:
        if message.from_user and not message.sender_chat:
            if await is_admin(message.chat.id, message.from_user.id):
                admin_groups.setdefault(message.from_user.id, set()).add(message.chat.id)
        await message.answer("На месте")
        return

    if message.chat.type == "private" and await can_answer_private(message.from_user.id):
        started_admins.add(message.from_user.id)
        await message.answer("На месте")

@dp.message(Command("help")) #/help
async def cmd_help(message: types.Message):
    if message.chat.type == "private":
        user_id = message.from_user.id
        if user_id not in started_admins or not await can_answer_private(user_id):
            return
    elif message.chat.type not in {"group", "supergroup"}:
        return

    await message.answer("Я записываю все сообщения из группы")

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
            return await handler(event, data) #передача соо дальше
        except TelegramMigrateToChat as error:
            file_logger.info(f"Смена id группы {event.chat.id} → {error.migrate_to_chat_id}")
        except TelegramAPIError as error:
            file_logger.warning(f"Ошибка тг в группе {event.chat.id} — {error.message}")
        return #не выполняем команду повторно после ошибки

    return await handler(event, data)

async def set_commands():
    user_commands = [
        BotCommand(command="start", description="Запустить бота"),
        BotCommand(command="help", description="Покажу что могу")
    ]
    await bot.set_my_commands(user_commands, scope=BotCommandScopeDefault())
    await bot.set_my_commands(user_commands, scope=BotCommandScopeAllChatAdministrators()) #на первом этапе у админов те же команды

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
