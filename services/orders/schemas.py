
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, EmailStr
from pydantic import Field, ConfigDict


# Richiesta del client
class OrderCreate(BaseModel):

    order_id: str = Field(
        min_length=1,
        max_length=64
    )

    email: EmailStr

    symbol: str = Field(
        min_length=1,
        max_length=32,
        pattern=r"^[A-Z0-9.-]+$"
    )

    side: Literal["BUY", "SELL"]

    quantity: int = Field(
        gt=0,
        le=2147483647,
        strict=True
    )


# Risposta restituita al client
class OrderResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    order_id: str
    email: EmailStr
    symbol: str
    side: Literal["BUY", "SELL"]
    quantity: int
    price: Decimal | None
    price_date: date | None
    status: Literal["PENDING", "EXECUTED", "REJECTED"]
    message: str
    created_at: datetime


# Risposta ricevuta da market_data
class LatestPriceResponse(BaseModel):

    symbol: str
    price_date: date

    close: Decimal = Field(
        gt=0,
        max_digits=20,
        decimal_places=6
    )
