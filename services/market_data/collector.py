
import os
import time
import httpx
import logging

from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from threading import Lock
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError

from .database import SessionLocal
from .models import Watchlist, DailyPrice
from services.common.logging_utils import request_scope


API_URL = "https://api.twelvedata.com/time_series"

API_KEY = os.getenv("TWELVE_DATA_API_KEY", "")

NEW_YORK = ZoneInfo("America/New_York")

logger = logging.getLogger(__name__)

request_lock = Lock()
last_request = 0.0


class ProviderError(Exception):
    pass


# Recupera gli ultimi prezzi giornalieri disponibili
def fetch_prices(symbol: str):

    global last_request

    if not API_KEY:
        raise ProviderError("API key not configured")

    now = datetime.now(NEW_YORK)

    params = {
        "symbol": symbol,
        "interval": "1day",
        "outputsize": 31,
        "country": "United States",
        "type": "Common Stock",
        "adjust": "none",
        "apikey": API_KEY
    }

    # Limitiamo la frequenza delle richieste
    with request_lock:

        elapsed = time.monotonic() - last_request

        if elapsed < 8:
            time.sleep(8 - elapsed)

        last_request = time.monotonic()

    # Chiamata alla fonte esterna
    try:

        response = httpx.get(
            API_URL,
            params=params,
            timeout=10.0
        )

        response.raise_for_status()

        data = response.json()

    except (httpx.HTTPError, ValueError):
        raise ProviderError(
            "Market data provider unavailable"
        ) from None

    # Controllo della risposta
    if not isinstance(data, dict):
        raise ProviderError("Invalid provider response")

    if data.get("status") != "ok":
        raise ProviderError("Market data request failed")

    prices = []

    try:

        if data["meta"]["currency"] != "USD":
            raise ProviderError("Unsupported currency")

        for item in data["values"]:

            price_date = date.fromisoformat(
                item["datetime"]
            )

            # Ignora eventuali rilevazioni future
            if price_date > now.date():
                continue

            # Non utilizzare la candela odierna
            # prima delle 17:00 di New York
            if price_date == now.date() and now.hour < 17:
                continue

            prices.append({
                "symbol": symbol,
                "price_date": price_date,
                "open": Decimal(item["open"]),
                "high": Decimal(item["high"]),
                "low": Decimal(item["low"]),
                "close": Decimal(item["close"]),
                "volume": int(item["volume"])
            })

    except (KeyError, ValueError, TypeError, InvalidOperation):
        raise ProviderError("Invalid price data") from None

    if not prices:
        raise ProviderError("No price data available")

    prices.sort(
        key=lambda price: price["price_date"],
        reverse=True
    )

    return prices[:30]


# Salva o aggiorna i prezzi giornalieri
def save_prices(db: Session, prices: list):

    for price in prices:

        statement = insert(DailyPrice).values(
            **price
        )

        statement = statement.on_conflict_do_update( # update se esiste già un record con la stessa chiave primaria

            index_elements=["symbol", "price_date"],

            set_={
                "open": statement.excluded.open,
                "high": statement.excluded.high,
                "low": statement.excluded.low,
                "close": statement.excluded.close,
                "volume": statement.excluded.volume
            }
        )

        db.execute(statement)


# Aggiorna tutti i titoli seguiti dagli utenti
def collect_all_prices():

    # Recupera i simboli senza duplicati
    with SessionLocal() as db:

        statement = select(
            Watchlist.symbol
        ).distinct()

        symbols = db.scalars(statement).all()

    updated = []
    failed = []

    # Raccoglie i prezzi di ogni titolo
    for symbol in symbols:

        try:

            prices = fetch_prices(symbol)

            with SessionLocal.begin() as db:

                save_prices(db, prices)

            updated.append(symbol)

            logger.info("Updated prices for %s", symbol)

        except (ProviderError, SQLAlchemyError):

            failed.append(symbol)

            logger.warning(
                "Price collection failed for %s",
                symbol
            )

    return {
        "updated": updated,
        "failed": failed
    }

# Esecuzione programmata della raccolta
def run_scheduled_collection():

    with request_scope():

        logger.info("Scheduled collection started")

        try:

            result = collect_all_prices()

        except Exception as error:

            logger.error(
                "Scheduled collection failed: %s",
                type(error).__name__
            )

            raise

        logger.info(
            "Scheduled collection completed: updated=%s failed=%s",
            len(result["updated"]),
            len(result["failed"])
        )

        return result
