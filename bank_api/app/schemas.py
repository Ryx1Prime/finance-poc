"""Схемы ответов API."""
import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    currency: str


class TransactionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    booked_on: date
    amount_kopecks: int
    category: str
    counterparty: str