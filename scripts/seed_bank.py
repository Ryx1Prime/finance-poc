"""Заполняет БД банка тестовыми данными: 10 клиентов, счета и операции за 6 месяцев.

Запуск из папки bank_api:  uv run python ../scripts/seed_bank.py
Данные детерминированы (фиксированный seed), повторный запуск пересоздаёт те же данные.
"""
import random
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "bank_api"))

from sqlalchemy import create_engine, delete  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.config import settings  # noqa: E402
from app.models import Account, Customer, Transaction  # noqa: E402
from build_realm import NAMESPACE, USERS, user_id  # noqa: E402

SEED = 42
MONTHS = 6

# Случайные траты: категория, получатели, диапазон суммы (руб.), среднее число операций в месяц
SPENDING = [
    ("Продукты", ["Пятёрочка", "Магнит", "Лента", "ВкусВилл"], 150, 3500, 14),
    ("Кафе и рестораны", ["Кофемания", "Додо Пицца", "Subway", "Теремок"], 300, 2500, 6),
    ("Транспорт", ["Яндекс Go", "Метро", "АЗС Лукойл"], 60, 1800, 10),
    ("Развлечения", ["Кинотеатр", "Steam", "Боулинг"], 300, 3000, 3),
    ("Одежда", ["Wildberries", "Ozon", "Lamoda"], 800, 9000, 2),
    ("Здоровье", ["Аптека 36,6", "Клиника"], 200, 5000, 2),
]


def month_start(today: date, back: int) -> date:
    """Первое число месяца, отстоящего на back месяцев назад от текущего."""
    index = today.year * 12 + (today.month - 1) - back
    return date(index // 12, index % 12 + 1, 1)


def build(today: date) -> tuple[list[Customer], list[Account], list[Transaction]]:
    customers, accounts, transactions = [], [], []
    for number, (username, first, last) in enumerate(USERS):
        rng = random.Random(f"{SEED}:{username}")
        customers.append(Customer(id=uuid.UUID(user_id(username)), full_name=f"{first} {last}"))

        card = Account(
            id=uuid.uuid5(NAMESPACE, f"{username}:card"),
            customer_id=uuid.UUID(user_id(username)), kind="card", currency="RUB",
        )
        accounts.append(card)
        savings = None
        if number % 2 == 0:  # накопительный счёт у каждого второго клиента
            savings = Account(
                id=uuid.uuid5(NAMESPACE, f"{username}:savings"),
                customer_id=uuid.UUID(user_id(username)), kind="savings", currency="RUB",
            )
            accounts.append(savings)

        salary = rng.randrange(60_000, 140_000, 1000)
        rent = rng.randrange(18_000, 40_000, 1000)
        phone = rng.choice([450, 600, 750])
        deposit = rng.randrange(3_000, 15_000, 1000)

        def add(account: Account, day: date, rubles: float, category: str, who: str) -> None:
            if day <= today:
                transactions.append(Transaction(
                    account_id=account.id, booked_on=day,
                    amount_kopecks=round(rubles * 100), category=category, counterparty=who,
                ))

        for back in range(MONTHS - 1, -1, -1):
            start = month_start(today, back)
            add(card, start + timedelta(days=9), salary, "Зарплата", "ООО «Работодатель»")
            add(card, start + timedelta(days=2), -rent, "Аренда", "Арендодатель")
            add(card, start + timedelta(days=11), -phone, "Связь", "МТС")
            add(card, start + timedelta(days=14), -299, "Подписки", "Яндекс Плюс")
            if savings:
                add(card, start + timedelta(days=10), -deposit, "Накопления", "Перевод на накопительный счёт")
                add(savings, start + timedelta(days=10), deposit, "Накопления", "Перевод с карты")
            for category, who, low, high, per_month in SPENDING:
                for _ in range(max(1, round(rng.gauss(per_month, per_month / 4)))):
                    day = start + timedelta(days=rng.randrange(0, 28))
                    amount = rng.uniform(low, high)
                    add(card, day, -round(amount, 2), category, rng.choice(who))
    return customers, accounts, transactions


def seed(session: Session, today: date) -> dict:
    session.execute(delete(Transaction))
    session.execute(delete(Account))
    session.execute(delete(Customer))
    customers, accounts, transactions = build(today)
    session.add_all(customers)
    session.flush()
    session.add_all(accounts)
    session.flush()
    session.add_all(transactions)
    session.commit()
    return {"customers": len(customers), "accounts": len(accounts), "transactions": len(transactions)}


def main() -> None:
    engine = create_engine(settings.database_url)
    with Session(engine) as session:
        print(seed(session, date.today()))


if __name__ == "__main__":
    main()