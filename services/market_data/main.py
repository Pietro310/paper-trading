
import os
import re
import httpx
import logging

from decimal import Decimal
from urllib.parse import quote
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from fastapi import Response, Query
from pydantic import EmailStr

from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert

from apscheduler.schedulers.background import BackgroundScheduler

from .database import Base, engine, get_db
from .models import Watchlist, DailyPrice

from .schemas import WatchlistCreate, WatchlistResponse
from .schemas import DailyPriceResponse
from .schemas import LatestPriceResponse, AveragePriceResponse

from .collector import fetch_prices, save_prices
from .collector import collect_all_prices
from .collector import NEW_YORK, ProviderError
from services.common.logging_utils import (
    install_http_logging,
    get_request_id
)
from .collector import run_scheduled_collection

USERS_URL = os.environ["USERS_URL"]

@asynccontextmanager
async def lifespan(app: FastAPI):

    Base.metadata.create_all(bind=engine)

    scheduler = BackgroundScheduler(
        timezone=NEW_YORK
    )

    scheduler.add_job(
    run_scheduled_collection,
    trigger="cron",
    day_of_week="mon-fri",
    hour=17,
    minute=0,
    max_instances=1,
    coalesce=True
)

    scheduler.start()

    try:
        yield

    finally:
        scheduler.shutdown(wait=True)
        engine.dispose()


app = FastAPI(
    title="Market Data Service",
    lifespan=lifespan
)


install_http_logging(app, "market_data")

@app.get("/health")
def health_check():

    return {
        "service": "market_data",
        "status": "ok"
    }


def check_user_exists(email: str) -> bool: 

    encoded_email = quote(email, safe="")

    try:

        response = httpx.get(
    f"{USERS_URL}/users/{encoded_email}/exists",
    timeout=3.0,
    headers={
        "X-Request-ID": get_request_id()
    }
)

        response.raise_for_status()

        data = response.json()

    except httpx.HTTPError:

        raise HTTPException(
            status_code=503,
            detail="Users service unavailable"
        )

    except ValueError:

        raise HTTPException(
            status_code=502,
            detail="Invalid response from users service"
        )

    if not isinstance(data, dict) or type(data.get("exists")) is not bool:

        raise HTTPException(
            status_code=502,
            detail="Invalid response from users service"
        )

    return data["exists"]


def normalize_symbol(symbol: str): #sostituisce il simbolo con la versione maiuscola e senza spazi

    symbol = symbol.strip().upper()

    if not re.fullmatch(r"[A-Z0-9.-]{1,32}", symbol):

        raise HTTPException(
            status_code=422,
            detail="Invalid symbol"
        )

    return symbol

#recupera la watchlist di un utente
@app.get( 
    "/watchlist/{email}",
    response_model=WatchlistResponse
)
def get_watchlist(
    email: EmailStr,
    db: Session = Depends(get_db)
):

    statement = select(
        Watchlist.symbol
    ).where(
        Watchlist.email == email
    ).order_by(
        Watchlist.symbol
    )

    symbols = db.scalars(statement).all()

    return WatchlistResponse(
        email=email,
        symbols=symbols
    )

#aggiunge un titolo alla watchlist di un utente
@app.post( 
    "/watchlist",
    response_model=WatchlistResponse
)
def add_symbol(
    request: WatchlistCreate,
    db: Session = Depends(get_db)
):

    email = request.email
    symbol = normalize_symbol(request.symbol)

    # Verifica esistenza dell'utente
    if not check_user_exists(email):

        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    # Controlla se l'utente segue gia il titolo
    existing = db.get(
        Watchlist,
        (email, symbol)
    )

    if existing is not None:

        return get_watchlist(email, db)

    # Verifica se altri utenti seguono il titolo
    statement = select(
        Watchlist.symbol
    ).where(
        Watchlist.symbol == symbol
    ).limit(1)

    existing_symbol = db.scalar(statement)

    # Chiude la transazione di sola lettura
    db.rollback()

    # Recupera lo storico se necessario
    if existing_symbol is None:

        try:

            prices = fetch_prices(symbol)

        except ProviderError:

            raise HTTPException(
                status_code=503,
                detail="Unable to retrieve market data"
            )

        save_prices(db, prices)

    # Inserisce il titolo nella watchlist
    statement = insert(Watchlist).values(
        email=email,
        symbol=symbol
    ).on_conflict_do_nothing(
        index_elements=["email", "symbol"]
    )

    db.execute(statement)

    db.commit()

    return get_watchlist(email, db)

#rimuove un titolo dalla watchlist di un utente
@app.delete(
    "/watchlist/{email}/{symbol}",
    status_code=204
)
def remove_symbol(
    email: EmailStr,
    symbol: str,
    db: Session = Depends(get_db)
):

    symbol = normalize_symbol(symbol)

    statement = delete(Watchlist).where(
        Watchlist.email == email,
        Watchlist.symbol == symbol
    )

    db.execute(statement)
    db.commit()

    return Response(status_code=204)

#ultimo prezzo disponibile di un titolo
@app.get(
    "/prices/{symbol}/latest",
    response_model=LatestPriceResponse
)
def get_latest_price(
    symbol: str,
    db: Session = Depends(get_db)
):

    symbol = normalize_symbol(symbol)

    statement = select(DailyPrice).where(
        DailyPrice.symbol == symbol
    ).order_by(
        DailyPrice.price_date.desc()
    ).limit(1)

    price = db.scalar(statement)

    if price is None:

        raise HTTPException(
            status_code=404,
            detail="Price not available"
        )

    return LatestPriceResponse(
        symbol=price.symbol,
        price_date=price.price_date,
        close=price.close
    )

#consultazione dello storico dei prezzi di un titolo
@app.get(
    "/prices/{symbol}/history",
    response_model=list[DailyPriceResponse]
)
def get_history(
    symbol: str,
    days: int = Query(default=30, ge=1, le=365),
    db: Session = Depends(get_db)
):

    symbol = normalize_symbol(symbol)

    statement = select(DailyPrice).where(
        DailyPrice.symbol == symbol
    ).order_by(
        DailyPrice.price_date.desc()
    ).limit(days)

    prices = db.scalars(statement).all()

    return [
        DailyPriceResponse.model_validate(price)
        for price in prices
    ]


#media delle chiusure 
@app.get(
    "/prices/{symbol}/average",
    response_model=AveragePriceResponse
)
def get_average_price(
    symbol: str,
    days: int = Query(default=5, ge=1, le=365),
    db: Session = Depends(get_db)
):

    symbol = normalize_symbol(symbol)

    statement = select(DailyPrice).where(
        DailyPrice.symbol == symbol
    ).order_by(
        DailyPrice.price_date.desc()
    ).limit(days)

    prices = db.scalars(statement).all()

    if not prices:

        raise HTTPException(
            status_code=404,
            detail="Price not available"
        )

    total = Decimal("0")

    for price in prices:

        total += price.close

    average = total / len(prices)

    return AveragePriceResponse(
        symbol=symbol,
        days=days,
        available_days=len(prices),
        average_close=average.quantize(
            Decimal("0.000001")
        ),
        price_date=prices[0].price_date
    )


#raccolta manuale dei prezzi giornalieri
@app.post("/collect")
def collect_now():

    return collect_all_prices()
