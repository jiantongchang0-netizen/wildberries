import pytest

from app.services.wildberries.parser import parse_many, parse_product_input


@pytest.mark.parametrize(
    ("value", "nm_id"),
    [
        ("https://www.wildberries.ru/catalog/12345678/detail.aspx", 12345678),
        ("https://www.wildberries.ru/catalog/12345678/detail.aspx/", 12345678),
        ("https://www.wildberries.ru/catalog/12345678/detail.aspx?targetUrl=SP", 12345678),
        ("https://m.wildberries.ru/catalog/12345678/detail.aspx", 12345678),
        ("https://wb.ru/catalog/12345678", 12345678),
        ("12345678", 12345678),
    ],
)
def test_valid_product_inputs(value: str, nm_id: int) -> None:
    result = parse_product_input(value)
    assert result.is_valid is True
    assert result.nm_id == nm_id
    assert result.normalized_url == f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"


@pytest.mark.parametrize(
    "value",
    [
        "https://example.com/catalog/12345678/detail.aspx",
        "https://www.wildberries.ru/catalog/detail.aspx",
        "file:///catalog/12345678",
        "https://user:pass@wildberries.ru/catalog/12345678",
        "",
    ],
)
def test_invalid_product_inputs(value: str) -> None:
    result = parse_product_input(value)
    assert result.is_valid is False
    assert result.reason


def test_batch_marks_duplicate_nm_id() -> None:
    results = parse_many(["12345678", "https://wildberries.ru/catalog/12345678/detail.aspx"])
    assert results[0].duplicate is False
    assert results[1].duplicate is True
