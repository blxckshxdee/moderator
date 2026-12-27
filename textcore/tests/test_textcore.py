import pytest
import textcore

def test_normalize(): 
    assert textcore.normalize("   ПРИВЕТ!!!    ")=="привет" #тест

def test_unicode():
    assert textcore.normalize("😀 €")=="😀 €"

def test_levenshtein():
    assert textcore.levenshtein("кот","кит")==1

def test_shingles():
    result=textcore.shingles("кот ест рыбу", 2)
    assert result=={"кот ест","ест рыбу"}

def test_jaccard():
    result=textcore.jaccard("кот ест рыбу", "кот ест корм", 2)
    assert result==pytest.approx(1/3) #сравнивает с погрешностью

def test_short_messages():
    assert textcore.jaccard("кот", "собака")==0.0

def test_duplicates():
    texts = ["кот ест рыбу", "сегодня сильный дождь", "кот ест рыбу"]
    groups=textcore.find_duplicates(texts)
    assert len(groups)==1
    assert set(groups[0])=={0, 2}

def test_invalid_k():
    with pytest.raises(ValueError): #проверяет выбросит ли исключение
        textcore.shingles("кот", 0)

def test_invalid_threshold():
    with pytest.raises(ValueError):
        textcore.find_duplicates(["кот", "кот"], 1.5)

