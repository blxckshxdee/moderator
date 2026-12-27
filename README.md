# Этап 1. Простой Telegram-бот

- Бот отвечает на /start и /help в тестовой группе.
- В личке на /start отвечает только админу или создателю этой группы.
- Записывает в message.log время, автора и текст каждого полученного соо из тестовой группы. Для фото и видео берет подпись, если она есть.

## Запуск в Windows без установки Python

1. Скачай Moderator-stage-1-win64.zip из Releases на GitHub. Распакуй всю папку Moderator туда, где можно создавать файлы. Оставь все файлы рядом с Moderator.exe.
2. Добавь бота админом своей тестовой группы и останови другие запущенные копии этого бота.
3. Открой .env в блокноте и заполни:

```dotenv
bot_token =
```

После bot_token = впиши токен от BotFather. Сохрани файл. 

Для запуска понадобится Python 3.12.

Открой PowerShell в папке с исходным кодом.

### 1. Создание виртуального окружения

```powershell
python -m venv .venv
```

### 2. Установка необходимых библиотек

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Настройка бота

Создай копию файла .env.example и переименуй ее в .env.

```powershell
Copy-Item .env.example .env
```

Впиши в .env токен своего бота.

```dotenv
bot_token=
```

### 4. Запуск бота

```powershell
& .\.venv\Scripts\python.exe '.\bot tz.py'
```

Чтобы остановить бота, нажми Ctrl+C.