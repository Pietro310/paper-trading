
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, EmailStr
from pydantic import Field, ConfigDict 


# Richiesta per seguire un titolo
class WatchlistCreate(BaseModel): 

    email: EmailStr
    symbol: str = Field(min_length=1, max_length=32)


# Risposta contenente la watchlist
class WatchlistResponse(BaseModel):

    email: EmailStr
    symbols: list[str]


# Prezzo giornaliero completo
class DailyPriceResponse(BaseModel): 

    model_config = ConfigDict(from_attributes=True)

    symbol: str
    price_date: date
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int


# Ultimo prezzo disponibile
class LatestPriceResponse(BaseModel):

    symbol: str
    price_date: date
    close: Decimal


# Media dei prezzi di chiusura
class AveragePriceResponse(BaseModel):

    symbol: str
    days: int
    available_days: int
    average_close: Decimal
    price_date: date
