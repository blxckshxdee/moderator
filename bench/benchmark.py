import random #генерация случайных чисел
import re #работа с регулярными выражениями
import string #наборы символов
from collections import defaultdict #словарь со значением по умолчанию
from statistics import median #получение медианы времени
from time import perf_counter #точное измерение времени

import textcore #подключение своей библиотеки на C++

def normalize(text): #нормализация текста на питоне
    letters = str.maketrans("abcehkmoptix", "авсенкмортих")
    signs = string.punctuation + "‐–—‘’“”…«»。！，？"

    text = text.translate(str.maketrans(
        "ABCDEFGHIJKLMNOPQRSTUVWXYZАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ",
        "abcdefghijklmnopqrstuvwxyzабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
    ))

    text = text.translate(letters) #замена похожих букв
    text = text.translate(str.maketrans("", "", signs)) #удаление знаков препинания

    return re.sub(r"[ \t\n\r\u00a0]+", " ", text).strip(" ")

def find_duplicates(texts, threshold=0.8, shingle_k=3): #поиск похожих текстов на питоне
    if not 0 <= threshold <= 1 or shingle_k < 1:
        raise ValueError("Неверный порог или размер шингла")

    if len(texts) < 2:
        return []

    if threshold == 0:
        return [list(range(len(texts)))]

    prime = 4294967291 #простое число для вычисления хешей
    seed = 42 #начальное значение генератора
    numbers = [] #список чисел для коэффициентов

    for _ in range(128):
        seed = seed * 48271 % 2147483647
        numbers.append(seed)

    pairs = list(zip(numbers[::2], numbers[1::2])) #64 пары коэффициентов

    parent = list(range(len(texts))) #сначала каждый текст в своей группе
    sizes = [1] * len(texts)

    def root(i):
        while parent[i] != i: #идем до главного элемента группы
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def unite(i, j):
        i, j = root(i), root(j)
        if i == j:
            return
        if sizes[i] < sizes[j]:
            i, j = j, i
        parent[j] = i #присоединяем меньшую группу к большей
        sizes[i] += sizes[j]

    seen = {} #словарь уже встреченных текстов
    buckets = defaultdict(list) #словарь для поиска кандидатов
    all_items = [] #шинглы всех текстов

    for i, text in enumerate(texts):
        clean = normalize(text) #нормализация текста
        words = re.findall("[a-zа-яё0-9]+", clean) #разбиение текста на слова

        k = shingle_k if len(words) >= shingle_k else 1

        items = set()

        for start in range(len(words) - k + 1):
            items.add(" ".join(words[start:start + k]))
            
        all_items.append(items) #сохранение шинглов

        if not clean:
            continue #пропуск пустого текста

        if clean in seen:
            unite(i, seen[clean]) #объединение одинаковых текстов
            continue

        seen[clean] = i #сохранение нового текста

        if not items:
            continue #если нет шинглов, пропускаем MinHash

        signature = [prime] * 64 #создание подписи MinHash

        for item in items:
            value = 2166136261

            for byte in item.encode("utf-8"):
                value = ((value ^ byte) * 16777619) & 0xffffffff

            value %= prime

            for h, (a, b) in enumerate(pairs):
                number = (a * value + b) % prime

                if number < signature[h]:
                    signature[h] = number

        candidates = set() #множество кандидатов для сравнения

        for band in range(16):
            start = band * 4
            key = (band, tuple(signature[start:start + 4]))

            candidates.update(buckets[key])
            buckets[key].append(i)

        for j in candidates:
            other = all_items[j]

            similarity = len(items & other) / len(items | other)

            if similarity >= threshold:
                unite(i, j)

    groups = defaultdict(list) #словарь найденных групп
    for i in range(len(texts)):
        groups[root(i)].append(i) #добавление индекса текста в свою группу

    result = []

    for group in groups.values():
        if len(group) > 1:
            result.append(group)

    return result

def make_texts(n): #генерация тестовых текстов
    rng = random.Random(42)
    texts = []

    for _ in range(n * 9 // 10):
        words = [str(rng.randrange(1000000)) for _ in range(16)]
        texts.append(" ".join(words))

    count = n // 20

    for i in range(count):
        texts.append(texts[i]) #точная копия

        original = texts[count + i]
        texts.append(original.rsplit(" ", 1)[0] + " 1000001") #замена последнего слова

    return texts

def measure(func, texts): #измерение времени работы функции
    times = []

    for _ in range(3):
        start = perf_counter()
        groups = func(texts, 0.8)
        times.append(perf_counter() - start)

    return median(times), sorted(sorted(group) for group in groups)

if __name__ == "__main__":
    for n in (1000, 10000):
        texts = make_texts(n)

        py_time, py_groups = measure(find_duplicates, texts)
        cpp_time, cpp_groups = measure(textcore.find_duplicates, texts)

        assert py_groups == cpp_groups, "Группы Python и C++ отличаются"

        count = n // 20
        expected = []

        for i in range(count):
            expected.append([i, 18 * count + 2 * i])
            expected.append([count + i, 18 * count + 2 * i + 1])

        assert py_groups == sorted(expected), "Не совпали ожидаемые пары"

        print(f"| {n} | {py_time:.4f} | {cpp_time:.4f} | {py_time / cpp_time:.2f}x | {len(py_groups)} |")
