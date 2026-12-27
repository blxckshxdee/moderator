#pragma once

#include <string>
#include <vector> //для std::vector
#include <unordered_set> //для множества шинглов
#include <cstddef>

namespace textcore {
    std::string normalize(const std::string& text);
    std::size_t levenshtein(const std::string& a, const std::string& b);
    std::unordered_set<std::string> shingles(const std::string& text, std::size_t k=3);
    double jaccard(const std::string& a, const std::string& b, std::size_t k=3);
    std::vector<std::vector<std::size_t>> find_duplicates(const std::vector<std::string>& texts, double threshold = 0.8, std::size_t shingle_k=3);
}