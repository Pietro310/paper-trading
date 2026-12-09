
from decimal import Decimal

from pydantic import BaseModel, EmailStr
from datetime import date
from typing import Literal
from pydantic import Field


# Richiesta di apertura di un portafoglio
class PortfolioCreate(BaseModel):
    email: EmailStr


# Rappresentazione di una posizione
class PositionResponse(BaseModel):
    symbol: str
    quantity: int


# Risposta contenente il portafoglio
class PortfolioResponse(BaseModel):
    email: EmailStr
    cash: Decimal
    positions: list[PositionResponse]


# Dati necessari per applicare un ordine
class OrderRequest(BaseModel):

    order_id: str = Field(min_length=1, max_length=64)
    email: EmailStr
    symbol: str = Field(min_length=1, max_length=32)
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0, le=2147483647, strict=True)
    price: Decimal = Field(
        gt=0,
        max_digits=20,
        decimal_places=6
    )
    price_date: date


# Esito dell'applicazione dell'ordine
class OrderResponse(BaseModel):

    order_id: str
    status: Literal["EXECUTED", "REJECTED"]
    message: str
