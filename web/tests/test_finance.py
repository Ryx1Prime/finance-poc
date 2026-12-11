"""Тесты выбора месяца и расчёта сводки."""
from datetime import date

from app.finance import month_range, summarize


def row(amount, category):
    return {"amount_kopecks": amount, "category": category}


def test_month_range_navigation():
    period = month_range("2026-01", date(2026, 12, 9))
    assert period["title"] == "Январь 2026"
    assert period["previous"]["key"] == "2025-12"
    assert period["next"]["key"] == "2026-02"
    assert (period["first"], period["last"]) == (date(2026, 1, 1), date(2026, 1, 31))


def test_current_month_has_no_next_and_bad_input_falls_back():
    assert month_range("2026-12", date(2026, 12, 9))["next"] is None
    assert month_range("мусор", date(2026, 12, 9))["key"] == "2026-12"
    assert month_range("2026-13", date(2026, 12, 9))["key"] == "2026-12"


def test_summarize_ignores_internal_transfers():
    result = summarize([
        row(1000000, "Зарплата"),
        row(-30000, "Продукты"),
        row(-10000, "Транспорт"),
        row(-500000, "Накопления"),
        row(500000, "Накопления"),
    ])
    assert result["income"] == 1000000
    assert result["expenses"] == 40000
    assert result["balance"] == 960000
    assert [c["name"] for c in result["categories"]] == ["Продукты", "Транспорт"]
    assert result["categories"][0]["percent"] == 75 and result["categories"][0]["width"] == 100


def test_summarize_empty():
    assert summarize([])["categories"] == [] and summarize([])["expenses"] == 0