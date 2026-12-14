from app.catalogue import _count_from_range

def test_count_from_content_range():
    assert _count_from_range("0-39/53304") == 53304

def test_count_unknown_total():
    assert _count_from_range("0-39/*") is None

def test_count_missing_header():
    assert _count_from_range(None) is None
