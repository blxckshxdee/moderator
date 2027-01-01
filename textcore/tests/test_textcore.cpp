#include <gtest/gtest.h>
#include "textcore.hpp"

#include <algorithm>
#include <stdexcept>
#include <string>
#include <unordered_set>
#include <vector>

using namespace textcore;

//тесты normalize
TEST(Normalize, EmptyString) { //тест
    EXPECT_EQ(normalize(""), ""); //проверка двух условий
}

TEST(Normalize, LowerCase) {
    EXPECT_EQ(normalize("ПРИВЕТ"), "привет");
}

TEST(Normalize, ExtraSpaces) {
    EXPECT_EQ(normalize("    кот    ест    "), "кот ест");
}

TEST(Normalize, Punctuation) {
    EXPECT_EQ(normalize("Привет!!!!"), "привет");
}

TEST(Normalize, MixedLanguages) {
    EXPECT_EQ(normalize("кaзино"), "казино");
}

TEST(Normalize, Unicode) {
    EXPECT_EQ(normalize("😀 €"), "😀 €");
}

//тесты levenshtein
TEST(Levenshtein, EmptyStrings) {
    EXPECT_EQ(levenshtein("",""), 0u);
}

TEST(Levenshtein, SameText) {
    EXPECT_EQ(levenshtein("кот","кот"), 0u);
}

TEST(Levenshtein, ReplaceCharacter) {
    EXPECT_EQ(levenshtein("кот","кит"), 1u);
}

TEST(Levenshtein, InsertCharacter) {
    EXPECT_EQ(levenshtein("кот","коты"), 1u);
}

TEST(Levenshtein, Emoji) {
    EXPECT_EQ(levenshtein("😀",""), 1u);
}

TEST(Levenshtein, MixedLanguages) {
    EXPECT_EQ(levenshtein("кoт","кот"), 1u);
}

//тесты shingles
TEST(Shingles, EmptyStrings) {
    EXPECT_TRUE(shingles("", 2).empty());
}

TEST(Shingles, TooShort) {
    EXPECT_TRUE(shingles("кот", 3).empty());
}

TEST(Shingles, TwoWords) {
    auto result=shingles("кот ест рыбу", 2);

    EXPECT_EQ(result.size(), 2u);
    EXPECT_EQ(result.count("кот ест"), 1u);
    EXPECT_EQ(result.count("ест рыбу"), 1u);
}

TEST(Shingles, UniqueWords) {
    EXPECT_EQ(shingles("кот кот кот", 1).size(), 1u);
}

TEST(Shingles, EmojiAndMixedLanguages) {
    auto result=shingles("кoт 😀 ест", 1);

    EXPECT_EQ(result.count("кот"), 1u);
    EXPECT_EQ(result.count("ест"), 1u);
    EXPECT_EQ(result.size(), 2u);
}

TEST(Shingles, InvalidK) {
    EXPECT_THROW(shingles("кот ест рыбу", 0), std::invalid_argument);
}

//тесты jaccard
TEST(Jaccard, EmptyStrings) {
    EXPECT_DOUBLE_EQ(jaccard("",""), 1.0); //проверка равенства чисел типа double
}

TEST(Jaccard, EqualTexts) {
    EXPECT_DOUBLE_EQ(jaccard("кот ест рыбу","кот ест рыбу"), 1.0);
}

TEST(Jaccard, DifferentTexts) {
    EXPECT_DOUBLE_EQ(jaccard("кот","собака"), 0.0);
}

TEST(Jaccard, PartialSimilarity) {
    EXPECT_NEAR(jaccard("кот ест рыбу","кот ест корм", 2), 1.0/3.0, 0.000001); //проверка с допустимой погрешностью
}

TEST(Jaccard, MixedLanguages) {
    EXPECT_DOUBLE_EQ(jaccard("кoт","кот"), 1.0);
}

TEST(Jaccard, DifferentEmoji) {
    EXPECT_DOUBLE_EQ(jaccard("😀","😡"), 0.0);
}

TEST(Jaccard, ShortMessage) {
    EXPECT_DOUBLE_EQ(jaccard("доброе утро", "спокойной ночи"), 0.0);
}

TEST(Jaccard, SameShortMessage) {
    EXPECT_DOUBLE_EQ(jaccard("ПРИВЕТ!!!!", "привет"), 1.0);
}

//тесты find_duplicates
TEST(FindDuplicates, EmptyInput) {
    EXPECT_TRUE(find_duplicates({}).empty());
}

TEST(FindDuplicates, SingleMessage) {
    EXPECT_TRUE(find_duplicates({"Привет"}).empty());
}

TEST(FindDuplicates, SameMessages) {
    auto groups=find_duplicates({"кот ест рыбу", "сегодня идет дождь", "кот ест рыбу"});

    ASSERT_EQ(groups.size(), 1u); //если условие не выполнится, то тест сразу обрывается
    std::vector<std::size_t> expected={0, 2};
    EXPECT_EQ(groups[0], expected);
}

TEST(FindDuplicates, DifferentMessages) {
    auto groups=find_duplicates({"кот ест рыбу", "сегодня идет дождь", "я читаю книгу"});

    EXPECT_TRUE(groups.empty());
}

TEST(FindDuplicates, EmojiAndMixedLanguages) {
    auto groups=find_duplicates({"ПРИВЕТ 😀", "привет 😀", "привeт 😀"});

    ASSERT_EQ(groups.size(), 1u);
    std::vector<std::size_t> expected={0, 1, 2};
    EXPECT_EQ(groups[0], expected);
}

TEST(FindDuplicates, InvalidThreshold) {
    EXPECT_THROW(find_duplicates({"кот", "пес"}, 1.5), std::invalid_argument);
}

TEST(FindDuplicates, ShortMessage) {
    auto groups=find_duplicates({"привет", "пока", "ПРИВЕТ!!!"});
    ASSERT_EQ(groups.size(), 1u);
    std::vector<std::size_t> expected={0, 2};
    EXPECT_EQ(groups[0], expected);
}

TEST(FindDuplicates, ZeroThreshold) {
    auto groups = find_duplicates({"кот", "собака", "рыба"}, 0.0);
    ASSERT_EQ(groups.size(), 1u);
    EXPECT_EQ(groups[0].size(), 3u);
}

TEST(FindDuplicates, InvalidK) {
    EXPECT_THROW(find_duplicates({"кот", "кот"}, 0.8, 0), std::invalid_argument);
}

TEST(FindDuplicates, OnlyEmoji) {
    auto groups=find_duplicates({"😀", "😀", "😐", "", "!!!"});
    ASSERT_EQ(groups.size(), 1u);
    std::vector<std::size_t> expected={0, 1};
    EXPECT_EQ(groups[0], expected);
}
