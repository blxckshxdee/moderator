# Этап 4. Telegram-бот модератор сообщений

- Отвечает на /start и /help в группе. Через /alerts админ подключает уведомления о рассылках.
- Записывает время, автора и текст сообщений группы в message.log
- Удаляет сообщения со словами из stopwords.txt и выдаёт предупреждения. При трёх предупреждениях ограничивает отправку сообщений.
- За шестое сообщение в течение 10 секунд ограничивает отправку сообщений на 5 минут. Счётчики ведутся отдельно по группам и сбрасываются при перезапуске.
- Проверяет ссылки по списку разрешённых доменов из config.py. Там же можно изменить лимиты и длительность ограничений.
- Принимает от администраторов команды /warn, /unwarn, /mute и /unmute в ответ на сообщение участника. Действия модерации записывает в admin.log.

## Запуск готового бота на Windows x64

Распакуй всю папку Moderator. Оставь папку libs и файлы .env, stopwords.txt рядом с Moderator.exe. Устанавливать Python для готовой сборки не нужно.

1. Добавь бота администратором своей тестовой супергруппы с правами удалять сообщения и ограничивать участников.
2. Создай или открой файл .env рядом с программой. После знака равно впиши токен от BotFather и сохрани файл.

```dotenv
bot_token=
```

```powershell
.\Moderator.exe
```


Для мута ответь на сообщение обычного участника супергруппы командой /mute 5. Число задаёт время в минутах. Боту нужны права ограничивать участников. Для досрочного снятия мута ответь на сообщение участника командой /unmute.

## Проверка рассылок

В своей тестовой группе отправь /alerts с аккаунта администратора. Перейди по ссылке и нажми «Старт» в личке. Бот проверит права и подтвердит подключение. На группу сохраняется один получатель. После перезапуска подключи уведомления заново.

Бот сравнивает новое сообщение с историей группы за последние 3600 секунд. Требуются три разных автора, включая текущего, и похожесть каждого сообщения на новое строго выше 0.8. Лимиты заданы в config.py. Сообщения администраторов и сообщения, отсеянные прежними правилами, в проверку не входят.

Для проверки отправь один и тот же тестовый текст с трёх обычных аккаунтов. Админ получит пример текста и две кнопки. «Удалить» удаляет сообщения из этой проверки, «Оставить» сохраняет их в группе. Решение записывается в admin.log. Повторное нажатие не удаляет сообщения снова. Проверка действует час. История и незавершённые проверки хранятся в памяти.

## Схема модулей

```text
bot tz.py (aiogram) → config.py, stopwords.txt
                    → textcore.pyd (normalize, jaccard) → уведомление админу
                    → message.log, admin.log
textcore/bindings.cpp → textcore/textcore.cpp → textcore.pyd
bench/benchmark.py → find_duplicates на Python и C++
tests/test_stage4.py → проверки бота без подключения к Telegram
```

## Запуск бота из исходников

Открой PowerShell в корне репозитория, где лежат bot tz.py и requirements.txt. Команды ниже рассчитаны на Python 3.12 x64. При первой настройке создай виртуальное окружение и установи зависимости.

```powershell
py -3.12 -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```


Сначала выполни шаги 1 и 2 из раздела сборки C++ ниже. Модуль .pyd и бот должны использовать одну версию Python. Настрой группу и .env. Из корня проекта запусти бота.

```powershell
$env:PYTHONPATH = (Resolve-Path .\build\textcore\Release).Path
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

requirements-dev.txt включает зависимости бота из requirements.txt, pybind11 для сборки модуля, pytest для тестов и PyInstaller для сборки exe. Если установил их выше, повторять команду не нужно.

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

В текущей версии должны пройти 35 тестов. При ошибке CTest покажет вывод упавшего теста.

### 4. Тесты Python

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\build\textcore\Release).Path
& $python -c "import textcore; print(textcore.__file__)"
& $python -m pytest -q .\textcore\tests\test_textcore.py .\tests
```

Проверь, что напечатанный путь ведёт к файлу .pyd в build\textcore\Release. Ожидаемый результат pytest — 22 passed. В новом окне PowerShell запускай весь блок целиком, чтобы заново задать пути.

## Бенчмарк Python и C++

Обе версии find_duplicates используют шинглы из трёх слов, MinHash, LSH, проверку Жаккаром и объединение групп. Порог в бенчмарке равен 0.8 включительно.

Каждый текст состоит из 16 числовых слов. В наборе 90% исходных текстов, 5% точных копий и 5% копий с заменой последнего слова. Программа проверяет совпадение групп между реализациями и с ожидаемыми парами.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\build\textcore\Release).Path
& $python .\bench\benchmark.py
```

Медиана трёх запусков на Windows x64, Python 3.12.0, C++ Release. Генерация данных в замер не входит.

| Текстов | Python, с | C++, с | Ускорение | Групп |
| 1 000   | 0.3194    | 0.0406 | 7.86x     | 100   |
| 10 000  | 3.5799    | 0.4012 | 8.92x     | 1 000 |

## Сборка релиза Windows x64

После сборки библиотеки и тестов выполни команды из корня проекта. Для новой сборки используй свободную папку вывода. В архив попадает пустой шаблон .env. Рабочий токен остаётся в корне проекта.

```powershell
$python = (Resolve-Path .\.venv\Scripts\python.exe).Path
$env:PYTHONPATH = (Resolve-Path .\build\textcore\Release).Path
$version = "stage-4"
$folder = ".\dist\$version\Moderator"
$zip = ".\dist\Moderator-$version-win64.zip"
if ((Test-Path $folder) -or (Test-Path $zip)) {
    throw "Папка сборки или архив уже существует"
}
& $python -m PyInstaller --distpath ".\dist\$version" --workpath ".\build\$version" .\Moderator.spec
if ($LASTEXITCODE) {
    throw "Ошибка сборки"
}
if (!(Test-Path "$folder\libs\textcore*.pyd")) {
    throw "Не найден textcore"
}
Copy-Item .\stopwords.txt "$folder\stopwords.txt"
Set-Content "$folder\.env" -Value 'bot_token=' -Encoding ascii
Compress-Archive -LiteralPath $folder -DestinationPath $zip
```