"""Клиент внешнего сервиса: запросы в Bank API с токеном пользователя."""
from datetime import date

import httpx

from app.config import settings

# В тестах сюда подставляется заглушка, чтобы не ходить в настоящий банк
transport: httpx.AsyncBaseTransport | None = None


class TokenRejected(Exception):
    """Банк не принял токен: он истёк или недействителен."""


class BankUnavailable(Exception):
    """Банк недоступен или вернул ошибку."""


async def _get(path: str, token: str, params: dict | None = None):
    try:
        async with httpx.AsyncClient(
            base_url=settings.bank_api_url, timeout=10, transport=transport
        ) as client:
            response = await client.get(
                path, params=params, headers={"Authorization": f"Bearer {token}"}
            )
    except httpx.HTTPError as exc:
        raise BankUnavailable(str(exc)) from exc
    if response.status_code == 401:
        raise TokenRejected
    if response.status_code >= 400:
        raise BankUnavailable(f"Bank API вернул {response.status_code}")
    return response.json()


async def get_accounts(token: str) -> list[dict]:
    return await _get("/v1/accounts", token)


async def get_transactions(token: str, account_id: str, start: date, end: date) -> list[dict]:
    params = {"from": start.isoformat(), "to": end.isoformat()}
    return await _get(f"/v1/accounts/{account_id}/transactions", token, params)