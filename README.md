# Этап 3.3. Telegram-бот модератор сообщений

Бот проверяет сообщения и подписи к медиа до выполнения команд. Учитываются обычные ссылки и адреса, спрятанные под текстом. Администраторы и владелец группы освобождены от автоматической модерации.

В группе /start отвечает «На месте», а /help показывает правила и команды. Для справки в личке сначала напиши /start в группе от своего аккаунта администратора, затем отправь боту /start и /help в личке. После перезапуска повтори эти шаги.

Для /mute 5 ответь на сообщение участника. Команды принимаются в обычных группах и супергруппах. Telegram позволяет ограничивать участников только в супергруппах при наличии прав у бота. Если Telegram отклонит запрос, бот сообщит об этом. При неудачном муте за предупреждения счётчик возвращается к предыдущему значению.

В архиве Moderator-stage-3.3-win64.zip библиотека textcore и её тесты лежат отдельно от бота. Бот этого этапа выполняет модерацию на Python. Для запуска тестов C++ открой PowerShell в распакованной папке Moderator и выполни команду.

```powershell
.\textcore\test_textcore.exe
```

- Отвечает на /start и /help
- Записывает время, автора и текст сообщений группы в message.log
- Удаляет сообщения со словами из stopwords.txt и выдаёт предупреждения. При трёх предупреждениях ограничивает отправку сообщений.
- За шестое сообщение в течение 10 секунд ограничивает отправку сообщений на 5 минут. Счётчики ведутся отдельно по группам и сбрасываются при перезапуске.
- Проверяет ссылки по списку разрешённых доменов из config.py. Там же можно изменить лимиты и длительность ограничений.
- Принимает от администраторов команды /warn, /unwarn, /mute и /unmute в ответ на сообщение участника. Действия модерации записывает в admin.log.

## Запуск готового бота на Windows x64

Распакуй всю папку Moderator. Оставь папку libs и файлы .env, stopwords.txt рядом с Moderator.exe. Python для запуска EXE не нужен.

1. Добавь бота администратором своей тестовой супергруппы с правами удалять сообщения и ограничивать участников.
2. Создай или открой файл .env рядом с программой. После знака равно впиши токен от BotFather и сохрани файл.

```dotenv
bot_token=
```

```powershell
.\Moderator.exe
```


## Запуск бота из исходников

Открой PowerShell в корне репозитория, где лежат bot tz.py и requirements.txt. Команды ниже рассчитаны на Python 3.12 x64. При первой настройке создай виртуальное окружение и установи зависимости.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
```


Настрой группу и .env. Запускай бота командой

```powershell
& .\.venv\Scripts\python.exe '.\bot tz.py'
```


## Библиотека textcore

```text
textcore/
├── CMakeLists.txt          Сборка библиотеки, модуля Python и тестов
├── textcore.hpp            Объявления функций
├── textcore.cpp            Реализация на C++
├── bindings.cpp            Доступ к функциям из Python через pybind11
└── tests/
    ├── test_textcore.cpp   Тесты C++ на GoogleTest
    └── test_textcore.py    Тесты модуля Python на pytest
```

### Функции библиотеки

- normalize(text) — приводит текст к единому виду перед сравнением.
- levenshtein(a, b) — считает количество правок между строками.
- shingles(text, k=3) — создаёт множество последовательностей из k соседних слов.
- jaccard(a, b, k=3) — оценивает сходство двух текстов.
- find_duplicates(texts, threshold=0.8, shingle_k=3) — находит группы похожих сообщений с помощью MinHash и LSH.

## Сборка C++ и модуля Python

Сначала создай .venv и установи requirements-dev.txt по инструкции выше. Отдельно установи CMake 3.24 или новее и Visual Studio Build Tools с компонентами «Разработка классических приложений на C++», MSVC и Windows SDK. Версия CMake должна поддерживать установленную версию Visual Studio.

Проект проверен с CMake 4.5.2 и Visual Studio Build Tools 2026. CTest входит в CMake. При первой настройке CMake скачает GoogleTest 1.17.0 с GitHub, поэтому нужен интернет.

Для установки библиотек, необходимых для сборки и тестирования, выполни команду

```powershell
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

### 1. Настройка CMake

Выполняй команды в одном окне PowerShell из корня проекта. Первые две строки определяют пути к Python и pybind11 из твоего окружения.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$pybind = (& $python -m pybind11 --cmakedir).Trim('"')
cmake -S .\textcore -B .\build\textcore -A x64 -DBUILD_TESTING=ON -DBUILD_PYTHON_MODULE=ON "-DPython_EXECUTABLE=$python" "-Dpybind11_DIR=$pybind"
```

Параметр -S указывает папку с CMakeLists.txt, а -B задаёт папку для сборки. BUILD_TESTING включает тесты C++, а BUILD_PYTHON_MODULE включает сборку модуля Python.

### 2. Сборка

```powershell
cmake --build .\build\textcore --config Release --target textcore test_textcore
```

После сборки в build\textcore\Release появятся test_textcore.exe и файл textcore*.pyd.

### 3. Тесты C++

```powershell
ctest --test-dir .\build\textcore -C Release --output-on-failure --no-tests=error
```

В текущей версии должны пройти 36 тестов. При ошибке CTest покажет вывод упавшего теста.

### 4. Тесты Python

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\build\textcore\Release).Path
& $python -c "import textcore; print(textcore.__file__)"
& $python -m pytest -q .\textcore\tests\test_textcore.py
```

Проверь, что напечатанный путь ведёт к файлу .pyd в build\textcore\Release. Ожидаемый результат pytest — 9 passed. В новом окне PowerShell запускай весь блок целиком, чтобы заново задать пути.

## Сборка EXE

```powershell
& .\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
& .\.venv\Scripts\python.exe -m PyInstaller .\Moderator.spec
Copy-Item -LiteralPath .\stopwords.txt -Destination .\dist\Moderator
```

Результат сборки появится в `dist\Moderator`. Для запуска создай рядом с EXE файл `.env` и укажи токен. В архив для публикации клади только пустую настройку `bot_token=`.

## Проверка бота без подключения к Telegram

Выполни команду в корне проекта после установки зависимостей.

```powershell
& .\.venv\Scripts\python.exe -m unittest discover -s tests
```
