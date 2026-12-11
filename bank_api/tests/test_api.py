"""Тесты Bank API: токены, права и доступ к чужим счетам."""
from tests.conftest import ALICE_CARD, BOB_CARD, OTHER_KEY, headers


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


def test_no_token_is_401(client):
    assert client.get("/v1/accounts").status_code == 401


def test_token_signed_with_foreign_key_is_401(client):
    assert client.get("/v1/accounts", headers=headers(key=OTHER_KEY)).status_code == 401


def test_expired_token_is_401(client):
    assert client.get("/v1/accounts", headers=headers(exp_in=-10)).status_code == 401


def test_wrong_audience_is_401(client):
    assert client.get("/v1/accounts", headers=headers(aud="other-service")).status_code == 401


def test_wrong_issuer_is_401(client):
    assert client.get("/v1/accounts", headers=headers(issuer="http://evil/realms/x")).status_code == 401


def test_missing_scope_is_403(client):
    h = headers(scope="openid accounts:read")
    assert client.get("/v1/accounts", headers=h).status_code == 200
    assert client.get(f"/v1/accounts/{ALICE_CARD}/transactions", headers=h).status_code == 403


def test_user_sees_only_own_accounts(client):
    data = client.get("/v1/accounts", headers=headers()).json()
    assert [a["id"] for a in data] == [str(ALICE_CARD)]


def test_foreign_account_is_404(client):
    r = client.get(f"/v1/accounts/{BOB_CARD}/transactions", headers=headers())
    assert r.status_code == 404
    assert "Борис-only" not in r.text


def test_transactions_and_date_filter(client):
    url = f"/v1/accounts/{ALICE_CARD}/transactions"
    assert len(client.get(url, headers=headers()).json()) == 2
    only_dec = client.get(url, params={"from": "2026-12-01"}, headers=headers()).json()
    assert [t["category"] for t in only_dec] == ["Транспорт"]