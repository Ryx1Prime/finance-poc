"""Бизнес-логика страницы: выбор месяца и сводка по операциям."""
import asyncio
import calendar
import re
from datetime import date, timedelta

from app import bank

MONTH_NAMES = [
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
]
KIND_NAMES = {"card": "Карта", "savings": "Накопительный счёт"}

# Переводы между своими счетами не считаем ни доходом, ни расходом
INTERNAL_CATEGORIES = {"Накопления"}


def month_range(month: str | None, today: date) -> dict:
    """Границы месяца и ссылки на соседние. Если параметр некорректный, берём текущий месяц."""
    match = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])", month or "")
    year, number = (int(match[1]), int(match[2])) if match else (today.year, today.month)
    first = date(year, number, 1)
    last = date(year, number, calendar.monthrange(year, number)[1])

    previous = (first - timedelta(days=1)).replace(day=1)
    following = last + timedelta(days=1)

    def link(day: date) -> dict:
        return {"key": day.strftime("%Y-%m"), "name": MONTH_NAMES[day.month - 1].capitalize()}

    return {
        "first": first,
        "last": last,
        "key": first.strftime("%Y-%m"),
        "title": f"{MONTH_NAMES[number - 1].capitalize()} {year}",
        "previous": link(previous),
        "next": link(following) if following <= today else None,
    }


def summarize(rows: list[dict]) -> dict:
    """Доходы, расходы и расходы по категориям. Все значения простые, чтобы их можно было кешировать."""
    real = [r for r in rows if r["category"] not in INTERNAL_CATEGORIES]
    income = sum(r["amount_kopecks"] for r in real if r["amount_kopecks"] > 0)
    expenses = -sum(r["amount_kopecks"] for r in real if r["amount_kopecks"] < 0)

    by_category: dict[str, int] = {}
    for r in real:
        if r["amount_kopecks"] < 0:
            by_category[r["category"]] = by_category.get(r["category"], 0) - r["amount_kopecks"]

    biggest = max(by_category.values(), default=1)
    categories = [
        {
            "name": name,
            "amount": amount,
            "percent": round(amount * 100 / expenses) if expenses else 0,
            "width": round(amount * 100 / biggest),
        }
        for name, amount in sorted(by_category.items(), key=lambda item: -item[1])
    ]
    return {
        "income": income,
        "expenses": expenses,
        "balance": income - expenses,
        "categories": categories,
    }


async def build_overview(token: str, first: date, last: date) -> dict:
    """Забирает данные у банка и собирает всё, что нужно странице."""
    accounts = await bank.get_accounts(token)
    per_account = await asyncio.gather(
        *(bank.get_transactions(token, a["id"], first, last) for a in accounts)
    )
    rows = [
        {
            "date": t["booked_on"],
            "counterparty": t["counterparty"],
            "category": t["category"],
            "account": KIND_NAMES.get(account["kind"], account["kind"]),
            "amount_kopecks": t["amount_kopecks"],
        }
        for account, items in zip(accounts, per_account)
        for t in items
    ]
    rows.sort(key=lambda r: r["date"], reverse=True)
    return {"transactions": rows, **summarize(rows)}