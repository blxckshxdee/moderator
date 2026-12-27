import asyncio #для обработки множества соо одновременно без лагов 
import logging #для логирования
import os #для работы с ос
import sys #для получения пути к запущенному exe
from pathlib import Path #работа с путями у файлам и папкам
from dotenv import load_dotenv #для загрузки данных из скрытых файлов
from aiogram import Bot, Dispatcher, types #бот, диспетчер событий, типы данных
from aiogram.filters import CommandStart, Command #фильтры для комманд

if getattr(sys, "frozen", False): #если запустили собранного бота
    BASE_DIR = Path(sys.executable).parent #папка с Moderator.exe
else:
    BASE_DIR = Path(__file__).parent #папка с файлом бота при запуске через питон
load_dotenv(dotenv_path=BASE_DIR / ".env") #ищет .env файл

TOKEN = os.getenv("bot_token")

if not TOKEN:
    raise ValueError("Не найден токен в файле")

file_logger = logging.getLogger("groupmessage") #создание объекта логгера
file_logger.setLevel(logging.INFO) #ставится уровень инфо
log_path = BASE_DIR / "message.log" #указывает файл для логов
file_handler = logging.FileHandler(log_path, encoding="utf-8") #создание обработчика
file_handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", datefmt = "%H:%M:%S %d.%m.%Y")) #создание формата строки 
file_logger.addHandler(file_handler) #прикрепление настройки файла к логгеру

bot = Bot(token=TOKEN)
dp = Dispatcher() #диспетчер бота

@dp.message.outer_middleware() #срабатывает до проверки фильтров
async def log_group_messages(handler, event: types.Message, data):
    if event.chat.type in {"group", "supergroup"}: 
        user = event.from_user #получает отправителя соо

        if user:
            author = f"{user.full_name} (@{user.username})" if user.username else f"{user.full_name} (ID: {user.id})"
        else:
            author = "no author"

        text = event.text or event.caption or "[медиа/стикер/без текста]" #получает текст соо
        file_logger.info(f"{author} | '{text}'") #запись соо в лог

    return await handler(event, data) #передача соо дальше на обработку


@dp.message(CommandStart()) #/start
async def cmd_start(message: types.Message): 
    await message.answer("На месте")

    

@dp.message(Command("help")) #/help
async def cmd_help(message: types.Message):
    await message.answer("Я записываю все сообщения из группы")

async def main(): #обновление главной функции 
    print("Запущен")
    await dp.start_polling(bot) #опрос тг на новые соо

if __name__ == "__main__": 
    asyncio.run(main())