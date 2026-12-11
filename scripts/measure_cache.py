"""Замер времени ответа страницы: данные из банка и из кеша.

Как запускать:
1. Войдите на сайт в браузере.
2. Скопируйте cookie finance_session (F12 -> Application -> Cookies -> localhost:8000).
3. В течение 5 минут после входа выполните из папки web:
       uv run python ../scripts/measure_cache.py ЗНАЧЕНИЕ_COOKIE
"""
import statistics
import sys
import time

import httpx

BASE_URL = "http://localhost:8000"
MONTH = "2026-11"
RUNS = 30


def timed_get(client: httpx.Client, url: str) -> tuple[httpx.Response, float]:
    started = time.perf_counter()
    response = client.get(url)
    return response, (time.perf_counter() - started) * 1000


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * share)]


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)

    client = httpx.Client(
        base_url=BASE_URL,
        cookies={"finance_session": sys.argv[1]},
        follow_redirects=False,
        timeout=30,
    )
    page = f"/dashboard?month={MONTH}"

    first = client.get(page)
    if first.status_code != 200:
        sys.exit(
            "Сессия не найдена или истекла: войдите на сайт заново и скопируйте свежую cookie."
        )

    from_bank, from_cache = [], []
    for _ in range(RUNS):
        client.post(f"/refresh?month={MONTH}")
        response, ms = timed_get(client, page)
        if "получены из банка" not in response.text:
            sys.exit("Ожидали данные из банка, но получили кеш. Замер прерван.")
        from_bank.append(ms)

        response, ms = timed_get(client, page)
        if "Данные из кеша" not in response.text:
            sys.exit("Ожидали данные из кеша, но получили банк. Замер прерван.")
        from_cache.append(ms)

    print(f"Страница {BASE_URL}{page}, число повторов: {RUNS}")
    print()
    print(
        "| Источник данных | Среднее, мс | Медиана, мс | 95-й процентиль, мс "
        "| Мин., мс | Макс., мс |"
    )
    print("|---|---|---|---|---|---|")
    for name, values in (("Банк (без кеша)", from_bank), ("Redis (из кеша)", from_cache)):
        print(
            f"| {name} | {statistics.mean(values):.0f} | {statistics.median(values):.0f} | "
            f"{percentile(values, 0.95):.0f} | {min(values):.0f} | {max(values):.0f} |"
        )
    print()
    speedup = statistics.median(from_bank) / statistics.median(from_cache)
    print(f"Ускорение по медиане: в {speedup:.1f} раза")


if __name__ == "__main__":
    main()