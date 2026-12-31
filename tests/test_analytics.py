from app.services.correlation import format_r, interpret_correlation, pearson


def test_pearson_basic_cases():
    assert pearson([], []) is None
    assert pearson([1], [2]) is None
    assert pearson([1, 2, 3], [2, 4, 6]) == 1.0
    assert pearson([1, 2, 3], [6, 4, 2]) == -1.0
    assert pearson([1, 2, 3], [1, 1, 1]) is None
    assert pearson([1, 2], [1, 2, 3]) is None
    r = pearson([1, 2, 3, 4], [1, 2, 2, 4])
    assert r is not None and 0.8 < r < 1.0


def test_correlation_text_formatting():
    assert format_r(None) == "r = —"
    assert format_r(0.6234) == "r = +0,62"
    assert format_r(-0.0781) == "r = −0,08"
    assert "Недостаточно разброса" in interpret_correlation(None)
    assert "положительная" in interpret_correlation(0.8)
    assert "отрицательная" in interpret_correlation(-0.45)
    assert "почти не выражена" in interpret_correlation(0.1)
