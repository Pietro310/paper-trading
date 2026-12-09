
from decimal import Decimal

from pydantic import BaseModel, EmailStr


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
