"""Общие фикстуры тестов Bank API: ключи, токены и тестовая база."""
import time
import uuid
from datetime import date

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import auth
from app.config import settings
from app.db import get_db
from app.main import app
from app.models import Account, Base, Customer, Transaction

ALICE = uuid.uuid4()
BOB = uuid.uuid4()
ALICE_CARD = uuid.uuid4()
BOB_CARD = uuid.uuid4()

PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeSigningKey:
    key = PRIVATE_KEY.public_key()


class FakeJwksClient:
    def get_signing_key_from_jwt(self, token):
        return FakeSigningKey()


def make_token(user=ALICE, scope="openid accounts:read transactions:read", aud="bank-api",
               exp_in=300, key=PRIVATE_KEY, issuer=None):
    now = int(time.time())
    claims = {"sub": str(user), "scope": scope, "aud": aud, "exp": now + exp_in,
              "iss": issuer or settings.oidc_issuer}
    return jwt.encode(claims, key, algorithm="RS256")


def headers(**kwargs):
    return {"Authorization": f"Bearer {make_token(**kwargs)}"}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setattr(auth, "jwks_client", FakeJwksClient())
    monkeypatch.setattr(settings, "simulated_latency_ms", 0)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    maker = sessionmaker(engine, expire_on_commit=False)
    with maker() as s:
        s.add_all([Customer(id=ALICE, full_name="Алиса"), Customer(id=BOB, full_name="Борис")])
        s.flush()
        s.add_all([Account(id=ALICE_CARD, customer_id=ALICE, kind="card"),
                   Account(id=BOB_CARD, customer_id=BOB, kind="card")])
        s.flush()
        s.add_all([
            Transaction(account_id=ALICE_CARD, booked_on=date(2026, 11, 1), amount_kopecks=-10000, category="Продукты", counterparty="Магнит"),
            Transaction(account_id=ALICE_CARD, booked_on=date(2026, 12, 1), amount_kopecks=-20000, category="Транспорт", counterparty="Метро"),
            Transaction(account_id=BOB_CARD, booked_on=date(2026, 12, 1), amount_kopecks=-99900, category="Секрет", counterparty="Борис-only"),
        ])
        s.commit()

    def override_db():
        with maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    yield TestClient(app)
    app.dependency_overrides.clear()