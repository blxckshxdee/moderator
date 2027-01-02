#include "textcore.hpp" //объявление функций

#include <random> 
#include <functional> //функциональные объекты и хеширование
#include <algorithm> //алгоритмы вроде std::min
#include <cstdint> //целые типы заданной разрядности uint
#include <stdexcept> //ошибки 
#include <string> //строки
#include <unordered_map> //хранение ключей и значений
#include <unordered_set> //хранение уникальных элементов 
#include <utility> //std::move и std::swap
#include <vector> //массивы 

namespace textcore { 
namespace {

std::uint32_t next_codepoint(const std::string& text, std::size_t& i) { //читает кодовую точку по одному
    const auto first=static_cast<unsigned char>(text[i]); //получения первого байта

    std::uint32_t cp=0;
    std::size_t length=0;

    if (first<=0x7F) { //однобайтовый символ
        cp=first;
        length=1;
    } else if (first>=0xC2 && first<=0xDF) { //двухбайтовая последовательность
        cp=first & 0x1F; //сохраняет 5 полезных битов
        length=2;
    } else if (first >= 0xE0 && first<=0xEF) { //трехбайтовая последовательность
        cp=first & 0x0F; //сохраняет 4 полезных бита
        length = 3;
    } else if (first>=0xF0 && first<=0xF4) { //четырехбайтовая последоваетельность
        cp=first & 0x07; //сохраняет 3 полезных бита
        length=4;
    } else {
        ++i; //проауск некоректного байта
        return 0xFFFD; //возвращает символ замены
    }

    if (length > text.size() - i) { //проверка хватит ли оставшихся байтов для чтения символа
        ++i;
        return 0xFFFD; //последовательность оборвана
    }

    for (std::size_t j=1; j<length; ++j) { //перебор оставшихся байтов
        const auto next=static_cast<unsigned char>(text[i+j]); //получения байта

        if ((next & 0xC0)!=0x80) { //проверка начинается ли продолжение с битов 10
            ++i;
            return 0xFFFD;
        }

        cp=(cp << 6)|(next & 0x3F); //сдвиг и добавление 6 новых битов
    }

    if ((length==3 && cp<0x800)||(length==4 && cp<0x10000)||(cp>=0xD800 && cp<=0xDFFF)||cp>0x10FFFF) { //исключает избытычные кодировки и недопустимые значения unicode
        ++i;
        return 0xFFFD;
    }

    i+=length;

    return cp;
}

std::vector<std::uint32_t> decode_utf8(const std::string& text) { //перевод байтов в кодовые точки

    std::vector<std::uint32_t> result; //массив кодовых точек

    std::size_t i = 0; 

    while (i < text.size()) { 
        result.push_back(next_codepoint(text, i));
    }

    return result;
}

std::string encode_utf8(const std::vector<std::uint32_t>& codepoints) { //перевод кодовых точек в строки
    std::string result; //строка результата

    for (std::uint32_t cp:codepoints) { //перебирает кодовые точки
        if (cp<=0x7F) { //символ занимает 1 байт
            result.push_back(static_cast<char>(cp)); 
        } else if (cp<=0x7FF) { //символ занимает 2 байта
            result.push_back(static_cast<char>(0xC0|(cp>>6))); 
            result.push_back(static_cast<char>(0x80|(cp& 0x3F))); 
        } else if (cp<=0xFFFF) { //символ занимает 3 байта
            result.push_back(static_cast<char>(0xE0|(cp>>12))); 
            result.push_back(static_cast<char>(0x80|((cp>>6) & 0x3F))); 
            result.push_back(static_cast<char>(0x80|(cp& 0x3F))); 
        } else { //символ занимает 4 байта
            result.push_back(static_cast<char>(0xF0|(cp>>18))); 
            result.push_back(static_cast<char>(0x80|((cp>>12) & 0x3F))); 
            result.push_back(static_cast<char>(0x80|((cp>>6) & 0x3F))); 
            result.push_back(static_cast<char>(0x80|(cp& 0x3F))); 
        }
    }

    return result;
}

bool is_space(std::uint32_t cp) { //проверка пробелов
    return cp==' ' || cp=='\t' || cp=='\n' || cp=='\r' || cp==0x00A0; //проверка всех видов пробела
}

bool is_punctuation(std::uint32_t cp) { //проверка пунктуации
    if ((cp>=0x21 && cp<=0x2F) || (cp>=0x3A && cp<=0x40) || (cp>=0x5B && cp<=0x60) || (cp>=0x7B && cp<=0x7E)) { //проверка диапазонов ASCII-знаков пунктуации и символов
        return true;
    }

    return cp==0x2010 || cp==0x2013 || cp==0x2014 || cp==0x2018 || cp==0x2019 || cp==0x201C || cp==0x201D || cp==0x2026 || cp==0x00AB || cp==0x00BB || cp==0x3002 || cp==0xFF01 || cp==0xFF0C || cp==0xFF1F; //проверка выбранных знаков Unicode, включая тире и кавычки
}

std::uint32_t to_lower(std::uint32_t cp) { //приведение к нижнему регсистру 
    if (cp>='A' && cp<='Z') { //проверка диапазона английских букв
        return cp + ('a' - 'A'); //перевод в нижний регистр
    }

    if (cp>=0x0410 && cp<=0x042F) { //проверка диапазона русских букв
        return cp+0x20; //перевод в нижний регистр
    }

    if (cp==0x0401) { //проерка Ё
        return 0x0451; //преобразование в ё
    }

    return cp;
}

std::uint32_t replace_lookalike(std::uint32_t cp) { //замена похожих букв
    switch (cp) {
        case 'A': case 'a': return 0x0430; //смотрит на английскую букву и возвращает код такойже русской
        case 'B': case 'b': return 0x0432;
        case 'C': case 'c': return 0x0441;
        case 'E': case 'e': return 0x0435;
        case 'H': case 'h': return 0x043D;
        case 'K': case 'k': return 0x043A;
        case 'M': case 'm': return 0x043C;
        case 'O': case 'o': return 0x043E;
        case 'P': case 'p': return 0x0440;
        case 'T': case 't': return 0x0442;
        case 'I': case 'i': return 0x0438;
        case 'X': case 'x': return 0x0445;
        default: return cp; //возвращаем исходный символ если ничего не подошло
    }
}

bool is_word_character(std::uint32_t cp) { //проверка символа на часть слова
    return (cp>='a' && cp<='z') || (cp>='0' && cp<='9') || (cp>=0x430 && cp<=0x044F) || (cp == 0x0451);
}

std::vector<std::string> split_words(const std::string& text) { //разбиение на слова
    std::vector<std::string> words; //вектор готовых слов
    std::vector<std::uint32_t> current_word; //вектор символов разбираемого слова

    for (std::uint32_t cp: decode_utf8(text)) { //декодирует и перебирает строку
        if (is_word_character(cp)) { //если символ прошел проверку
            current_word.push_back(cp); //добовляем его
        } else if (!current_word.empty()) { //встретился разделитель
            words.push_back(encode_utf8(current_word)); 
            current_word.clear(); //очищает временный вектор
        }
    }

    if (!current_word.empty()) { //если строка без разделителя
        words.push_back(encode_utf8(current_word)); 
    }

    return words;
}

}

std::string normalize(const std::string& text) { //приводит текст к единому виду
    const auto input=decode_utf8(text); //получаем кодовые точки
    std::vector<std::uint32_t> output; //вектор результата
    bool previous_was_space = true; //был ли предыдущий символ пробелом

    for (std::uint32_t cp: input) { //обработка символа
        cp=to_lower(cp);
        cp=replace_lookalike(cp);

        if (is_space(cp)) { //добавление пробела
            if (!previous_was_space) { 
                output.push_back(' ');
                previous_was_space=true;
            }

            continue;
        }

        if (is_punctuation(cp)) { 
            continue;
        }

        output.push_back(cp); //добавление обычного символа
        previous_was_space = false; //последний не пробел
    }

    if (!output.empty() && output.back()==' ') { //удаление пробела в конце
        output.pop_back(); //удалет последний элемент
    }

    return encode_utf8(output); //возвращает строку
}

std::size_t levenshtein(const std::string& a, const std::string& b) { //вычисление расстояния левенштейна между словами

    const auto& shorter=a.size()<=b.size() ? a : b; //выбирает строку, которая занимает мнньше байтов
    const auto& longer=a.size()<=b.size() ? b : a;
    const auto right=decode_utf8(shorter);

    std::vector<std::size_t> previous(right.size()+1); //предыдущая строка таблицы расстояний
    std::vector<std::size_t> current(right.size()+1); //текущая строка таблицы расстояния 

    for (std::size_t j=0; j<=right.size(); ++j) { //заполнение начальной строки таблицы
        previous[j]=j; //для получения j символов из пустой строки нужно j вставок 
    }

    std::size_t position=0; 
    std::size_t row=0; 

    while (position<longer.size()) { //читает длинную строку
        const auto cp=next_codepoint(longer, position); //получает кодовую точку и обновляет индекс

        ++row;

        current[0]=row;

        for (std::size_t j=1; j<=right.size(); ++j) { //сравнивает текущий символ с символами короткой строки 
            const std::size_t cost=cp==right[j-1] ? 0 : 1; //совпадение +0, замена +1

            current[j] = std::min({previous[j] + 1, current[j - 1] + 1, previous[j - 1] + cost}); //удаление, вставка или совпадение
        }

        std::swap(previous, current); //вычисленная строка становится предыдущей
    }

    return previous[right.size()]; //возвращает минимальное количество измененеий
}

std::unordered_set<std::string> shingles(const std::string& text, std::size_t k){ //множество уникальных последовательностей из k соседних слов
    if (k==0) { //проверка на хотя бы одно слово
        throw std::invalid_argument("k must be greater than 0");
    }

    const auto words=split_words(normalize(text)); //сначала нормализуется, после разделяется
    std::unordered_set<std::string> result; //хранит уникальные элементы

    if (words.size()<k) { 
        return result;
    }

    for (std::size_t i=0; i+k<=words.size(); ++i) { //создание шинглов
        std::string shingle=words[i]; 

        for (std::size_t j=1; j<k; ++j) { //пребирает слова в шингле
            shingle+=" "+words[i+j]; //добавляет пробел и слово
        } 

        result.insert(shingle); //добавление шингла в множество
    }
    
    return result;
}

double jaccard(const std::string& a, const std::string& b, std::size_t k) { //вычисление сходства двух текстов по коэффициенту жаккарда
    auto left=shingles(a, k); //шинглы для текстов 
    auto right=shingles(b, k);

    if (left.empty()) {
        left=shingles(a, 1);
    }

    if (right.empty()) {
        right=shingles(b, 1); 
    }

    if (left.empty() && right.empty()) {
        return normalize(a)==normalize(b) ? 1.0 : 0.0;
    }

    std::size_t intersection=0; //подсчет общих элементов

    for (const auto& item:left) { //счетчик совпадений 
        if (right.count(item)!=0) { //проверка наличия элемента во втором множестве
            ++intersection;
        }
    }

    const std::size_t union_size=left.size()+right.size()-intersection; //получение числа уникальных шинглов в объединении

    return static_cast<double>(intersection)/static_cast<double>(union_size); //получение числа схожести
}

std::vector<std::vector<std::size_t>> find_duplicates(const std::vector<std::string>& texts, double threshold, std::size_t shingle_k) { //ищет дубликаты
    if (!(threshold>=0.0 && threshold<=1.0)) {
        throw std::invalid_argument("threshold must be between 0 and 1");
    }

    if (shingle_k==0) {
        throw std::invalid_argument("shingle_k must be greater than zero");
    }

    if (texts.size()<2) { 
        return {};
    }

    if (threshold==0.0) { 
        std::vector<std::size_t> group; 

        for (std::size_t i=0; i<texts.size(); ++i) { 
            group.push_back(i); 
        }

        return {group};
    }

    constexpr std::size_t HASH_COUNT=64; //количество чисел MinHash
    constexpr std::size_t BANDS=16; // количество полос LSH
    constexpr std::size_t ROWS=4; //количество чисел в одной полосе

    constexpr std::uint64_t PRIME=4294967291ULL; //простое число для вычисления хешей по модулю

    std::minstd_rand generator(42); //генератор чисел 

    std::vector<std::uint64_t> a(HASH_COUNT); //массив множителей хеш функций 
    std::vector<std::uint64_t> b(HASH_COUNT); //массив слогаемых хеш функций 

    for (std::size_t i = 0; i < HASH_COUNT; ++i) { //создает пару коэффециентов для каждой позиции minhash
        a[i] = generator(); //коэф умножение
        b[i] = generator(); //коэф сложения
    }

    std::vector<std::unordered_set<std::string>> all_shingles; //хранение шинглов

    all_shingles.reserve(texts.size());

    for (const auto& text:texts) { //получение шинглов текста
        auto items=shingles(text, shingle_k);

        if (items.empty()) {
            items=shingles(text, 1);
        }
        all_shingles.push_back(std::move(items));
    }

    std::vector<std::size_t> parent(texts.size());
    std::vector<std::size_t> group_size(texts.size(), 1);

    for (std::size_t i=0; i<texts.size(); ++i) { //заполнение parent
        parent[i]=i;
    }

    auto find_root=[&parent](std::size_t x) { //находит корень группы
        while (parent[x]!=x) { 
            parent[x]=parent[parent[x]]; //сокращает путь от элемента до корня группы
            x=parent[x]; 
        }

        return x;
    };

    auto unite=[&parent, &group_size, &find_root] (std::size_t x, std::size_t y) { //объединение 2 групп
        x=find_root(x);
        y=find_root(y);

        if (x==y) { 
            return;
        }

        if (group_size[x]<group_size[y]) {
            std::swap(x, y);
        }

        parent[y]=x;
        group_size[x]+=group_size[y]; 
    };

    std::unordered_map<std::string, std::vector<std::size_t>> buckets; //индекс LSH

    std::unordered_map<std::string, std::size_t> seen_texts;

    seen_texts.reserve(texts.size());

    auto hash_shingle=[PRIME](const std::string& text) { //превращение шинглов в число
        std::uint32_t hash=2166136261u;

        for (unsigned char c:text) { //перебирает байты строки
            hash^=c;
            hash*=16777619u;
        }

        return static_cast<std::uint64_t>(hash) % PRIME; //преобразовывает хеш в 64 битное число и берет остаток от деления
    };

    for (std::size_t i=0; i<texts.size(); ++i) { //обработка сообщений по одному
        const auto normalized=normalize(texts[i]); //нормализация соо

        if (normalized.empty()) {
            continue; //пропуск пустого текста
        }

        auto it=seen_texts.find(normalized); //поиск одинакового текста

        if (it!=seen_texts.end()) {
            unite(i, it->second); //объединение одинаковых соо
            continue;
        }

        seen_texts.emplace(normalized, i); //сохранение нового текста

        if (all_shingles[i].empty()) {
            continue; //если нет шинглов, пропускаем MinHash
        }

        std::vector<std::uint64_t> signature(HASH_COUNT, PRIME); //подпись MinHash

        for (const auto& shingle:all_shingles[i]) { 
            const std::uint64_t value = hash_shingle(shingle); //шингл в число

            for (std::size_t h=0; h<HASH_COUNT; ++h) { //вычисление 64 значения
                const std::uint64_t hash_value=(a[h]*value+b[h])%PRIME; 
                    
                signature[h]=std::min(signature[h], hash_value);
            }
        }

        std::unordered_set<std::size_t> candidates; 
        std::vector<std::string> keys; //ключи всех полос текущего соо

        keys.reserve(BANDS); //выделение места под ключи

        for (std::size_t band=0; band<BANDS; ++band) { 
            std::string key=std::to_string(band); //число в строку

            for (std::size_t row=0; row<ROWS; ++row) { 
                const std::size_t index=band*ROWS+row; //индекс в общем массиве

                key+=":"+std::to_string(signature[index]); 
            }

            keys.push_back(key); 

            auto it=buckets.find(key);

            if(it!=buckets.end()) {
                for (std::size_t other:it->second) {
                    candidates.insert(other);
                }
            }
        }

        for (std::size_t other:candidates) { //проверка на сходство
            const auto& left=all_shingles[i]; //шингл текущего соо
            const auto& right=all_shingles[other];

            std::size_t intersection=0; 

            for (const auto& item:left) { //количество общих шинглов 
                if (right.count(item)!=0) { 
                    ++intersection;
                }
            }

            const std::size_t union_size=left.size()+right.size()-intersection; //количество уникальных шинглов

            const double similarity=static_cast<double>(intersection)/static_cast<double>(union_size); //

            if (similarity >= threshold) { //объединяет группы, если сходство достигло порога
                unite(i, other);
            }
        }

        for (const auto& key:keys) { //добавление соо в индекс
            buckets[key].push_back(i);
        }
    }

    std::unordered_map<std::size_t, std::vector<std::size_t>> groups; //создание словаря групп

    for (std::size_t i=0; i<texts.size(); ++i) { //заполнение словаря
        groups[find_root(i)].push_back(i);
    }

    std::vector<std::vector<std::size_t>> result; //массив готовых групп

    for(auto& entry:groups) { //
        if (entry.second.size()>1) {
            result.push_back(std::move(entry.second)); //добавление в итоговый массив
        }
    }

    return result;
}

}
