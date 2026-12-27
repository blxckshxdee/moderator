import asyncio #для обработки множества соо одновременно без лагов 
import logging #для логирования
import os #для работы с ос
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from aiogram import Bot, Dispatcher, types, F #бот, диспетчер событий, типы данных, магический фильтр 
from aiogram.filters import CommandStart, Command #фильтры для комманд

BASE_DIR = Path(__file__).parent #определение путь папки файла
load_dotenv(dotenv_path=BASE_DIR / ".env") #ищет .env файл

TOKEN = os.getenv("bot_token")

if not TOKEN:
    raise ValueError("Не найден токен в файле")

file_logger = logging.getLogger("groupmessage") #создание объекта логгера
file_logger.setLevel(logging.INFO) #ставится уровень инфо
log_path = Path(__file__).parent / "message.log" #указывает файл для логов
file_handler = logging.FileHandler(log_path, encoding="utf-8") #создание обработчика
file_handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", datefmt = "%H:%M:%S %d.%m.%Y")) #создание формата строки 
file_logger.addHandler(file_handler) #прикрепление настройки файла к логгеру

bot = Bot(token=TOKEN)
dp = Dispatcher() #диспетчер бота

@dp.message(F.chat.type.in_({"group", "supergroup"})) #ловит соо в группах отличное от команд
async def log_group_messages(message: types.Message): #логирование 
    user = message.from_user
    if user:
        author = f"{user.full_name} (@{user.username})" if user.username else f"{user.full_name} (ID: {user.id})"
    else:
        author = "no author"
    text = message.text or message.caption or "[медиа/стикер/без текста]"
    file_logger.info(f"{author} | '{text}'")

    member = await bot.get_chat_member(message.chat.id, user.id)
    if member.status in {"administrator", "creator"}:
        return

@dp.message(CommandStart()) #сработает только если написать /start
async def cmd_start(message: types.Message): 
    await message.answer("На месте")

@dp.message(Command("help")) #сработает только если написать /help
async def cmd_help(message: types.Message):
    await message.answer("Я записываю все сообщения из группы")

async def main(): 
    print("Запущен")
    await dp.start_polling(bot) 

if __name__ == "__main__": 
    asyncio.run(main())