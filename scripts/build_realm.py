"""Собирает keycloak/realm-bank.json из realm-export.json и добавляет 10 тестовых пользователей.

Запуск из корня проекта:  python3 scripts/build_realm.py
Секреты берутся из .env, поэтому итоговый файл в git не попадает.
"""
import json
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Фиксированное пространство имён: один и тот же username всегда даёт один и тот же UUID.
# Тот же расчёт использует генератор данных банка, поэтому id в Keycloak и в БД совпадают.
NAMESPACE = uuid.UUID("6f1d2c9e-3b7a-4f58-9a41-0c5d8e2b7a10")

USERS = [
    ("alice", "Алиса", "Смирнова"),
    ("bob", "Борис", "Кузнецов"),
    ("carol", "Карина", "Попова"),
    ("dave", "Денис", "Волков"),
    ("erin", "Елена", "Соколова"),
    ("frank", "Фёдор", "Лебедев"),
    ("grace", "Галина", "Новикова"),
    ("heidi", "Хелена", "Морозова"),
    ("ivan", "Иван", "Петров"),
    ("judy", "Юлия", "Орлова"),
]


def user_id(username: str) -> str:
    return str(uuid.uuid5(NAMESPACE, username))


def read_env(path: Path) -> dict:
    env = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key] = value
    return env


def main() -> None:
    env = read_env(ROOT / ".env")
    realm = json.loads((ROOT / "keycloak" / "realm-export.json").read_text(encoding="utf-8"))

    # В экспорте секрет клиента замаскирован звёздочками, задаём его сами
    for client in realm["clients"]:
        if client["clientId"] == "finance-web":
            client["secret"] = env["FINANCE_WEB_SECRET"]
            client.setdefault("attributes", {})["post.logout.redirect.uris"] = "http://localhost:8000/"

    realm["users"] = [
        {
            "id": user_id(username),
            "username": username,
            "email": f"{username}@example.com",
            "firstName": first,
            "lastName": last,
            "enabled": True,
            "emailVerified": True,
            "credentials": [
                {"type": "password", "value": env["TEST_USER_PASSWORD"], "temporary": False}
            ],
        }
        for username, first, last in USERS
    ]

    out = ROOT / "keycloak" / "realm-bank.json"
    out.write_text(json.dumps(realm, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Готово: {out.relative_to(ROOT)}, пользователей: {len(USERS)}")



if __name__ == "__main__":
    main()