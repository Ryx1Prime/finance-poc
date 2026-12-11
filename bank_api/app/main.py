"""Маршруты Bank API: счета клиента и операции по ним."""
import time
import uuid
from datetime import date

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import Principal, require_scope
from app.config import settings
from app.db import get_db
from app.models import Account, Transaction
from app.schemas import AccountOut, TransactionOut

app = FastAPI(title="Учебный Bank API", version="1.0")


def simulate_latency() -> None:
    time.sleep(settings.simulated_latency_ms / 1000)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/v1/accounts", response_model=list[AccountOut])
def list_accounts(
    principal: Principal = Depends(require_scope("accounts:read")),
    db: Session = Depends(get_db),
):
    simulate_latency()
    # Владелец берётся только из проверенного токена
    return db.scalars(
        select(Account).where(Account.customer_id == principal.user_id).order_by(Account.kind)
    ).all()


@app.get("/v1/accounts/{account_id}/transactions", response_model=list[TransactionOut])
def list_transactions(
    account_id: uuid.UUID,
    date_from: date | None = Query(None, alias="from"),
    date_to: date | None = Query(None, alias="to"),
    principal: Principal = Depends(require_scope("transactions:read")),
    db: Session = Depends(get_db),
):
    simulate_latency()
    account = db.scalar(
        select(Account).where(Account.id == account_id, Account.customer_id == principal.user_id)
    )
    if account is None:
        # Чужой счёт даёт 404, а не 403: не раскрываем, что он существует
        raise HTTPException(404, "Счёт не найден")
    query = select(Transaction).where(Transaction.account_id == account.id)
    if date_from:
        query = query.where(Transaction.booked_on >= date_from)
    if date_to:
        query = query.where(Transaction.booked_on <= date_to)
    return db.scalars(query.order_by(Transaction.booked_on.desc(), Transaction.id.desc())).all()