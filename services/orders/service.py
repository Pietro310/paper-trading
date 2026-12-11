
import os
import grpc
import httpx
import logging

from fastapi import HTTPException
from pydantic import ValidationError

from sqlalchemy.dialects.postgresql import insert

from .database import SessionLocal
from .models import Order
from .schemas import OrderCreate, OrderResponse
from .schemas import LatestPriceResponse
from .grpc_client import send_order
from services.common.logging_utils import get_request_id
from urllib.parse import quote

MARKET_DATA_URL = os.environ["MARKET_DATA_URL"]
USERS_URL = os.environ["USERS_URL"] #individua il microservizio users all'interno della rete docker
logger = logging.getLogger(__name__)


# Verifica se l'utente esiste ancora
def check_user_exists(email: str):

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

    if (
        not isinstance(data, dict)
        or type(data.get("exists")) is not bool
    ):

        raise HTTPException(
            status_code=502,
            detail="Invalid response from users service"
        )

    return data["exists"]


# Recupera l'ultima chiusura disponibile
def get_latest_price(symbol: str):

    try:

        response = httpx.get(
    f"{MARKET_DATA_URL}/prices/{symbol}/latest",
    timeout=3.0,
    headers={
        "X-Request-ID": get_request_id()
    }
)

        # Nessun prezzo disponibile
        if response.status_code == 404:
            return None

        response.raise_for_status()

    except httpx.HTTPError:

        raise HTTPException(
            status_code=503,
            detail="Market data service unavailable"
        )

    try:

        price = LatestPriceResponse.model_validate(
            response.json()
        )

    except (ValueError, ValidationError):

        raise HTTPException(
            status_code=502,
            detail="Invalid response from market data"
        )

    if price.symbol != symbol:

        raise HTTPException(
            status_code=502,
            detail="Unexpected symbol from market data"
        )
    #aggiunta di log per il prezzo recuperato
    logger.info(
    "Market price retrieved: symbol=%s close=%s date=%s",
    price.symbol,
    price.close,
    price.price_date
)
    return price


# Registra un nuovo ordine oppure verifica un retry
def register_order(request: OrderCreate):

    with SessionLocal.begin() as db:

        statement = insert(Order).values(
            order_id=request.order_id,
            email=request.email,
            symbol=request.symbol,
            side=request.side,
            quantity=request.quantity,
            status="PENDING",
            message=""
        ).on_conflict_do_nothing(
            index_elements=["order_id"]
        )

        db.execute(statement)

        order = db.get(
            Order,
            request.order_id
        )

        # L'identificativo deve riferirsi sempre
        # alla stessa operazione
        if (
            order.email != request.email
            or order.symbol != request.symbol
            or order.side != request.side
            or order.quantity != request.quantity
        ):

            raise HTTPException(
                status_code=409,
                detail="Order ID already used with different data"
            )




# Verifica l'utente e memorizza il prezzo dell'ordine
def prepare_price(order_id: str):

    with SessionLocal.begin() as db:

        order = db.get(
            Order,
            order_id,
            with_for_update=True
        )

        # L'ordine ha gia un esito definitivo
        if order.status != "PENDING":
            return

        # L'ordine era gia stato autorizzato
        # e il prezzo era stato memorizzato
        if order.price is not None:
            return

        # Verifica esistenza dell'utente
        if not check_user_exists(order.email):

            order.status = "REJECTED"
            order.message = "User not found"

            logger.warning(
                "Order rejected: order_id=%r user not found",
                order_id
            )

            return

        # Richiesta REST a market_data
        price = get_latest_price(order.symbol)

        if price is None:

            order.status = "REJECTED"
            order.message = "Price not available"

            return

        order.price = price.close
        order.price_date = price.price_date




# Invia l'ordine a portfolio
def execute_order(order_id: str):

    with SessionLocal.begin() as db:

        order = db.get(
            Order,
            order_id,
            with_for_update=True
        )

        # Se gia concluso, restituisce lo stesso esito
        if order.status != "PENDING":

            return OrderResponse.model_validate(order)

        if order.price is None or order.price_date is None:

            raise HTTPException(
                status_code=500,
                detail="Order price not prepared"
            )

        try:

            # Chiamata gRPC
            response = send_order(order)

        except grpc.RpcError as error:

            logger.warning(
                "gRPC failure for order %s: %s",
                order_id,
                error.code()
            )

            if error.code() == grpc.StatusCode.ALREADY_EXISTS:

                raise HTTPException(
                    status_code=409,
                    detail="Order conflict in portfolio"
                )

            raise HTTPException(
                status_code=503,
                detail="Order outcome unknown. Retry with same order ID"
            )

        # Controllo della risposta ricevuta
        if (
            response.order_id != order.order_id
            or response.status not in ("EXECUTED", "REJECTED")
        ):

            raise HTTPException(
                status_code=502,
                detail="Invalid response from portfolio"
            )

        # Memorizza l'esito restituito da portfolio
        order.status = response.status
        order.message = response.message

        return OrderResponse.model_validate(order)



# Coordina l'intera esecuzione
def process_order(request: OrderCreate):

    logger.info(
        "Order received: order_id=%r side=%s symbol=%s quantity=%s",
        request.order_id,
        request.side,
        request.symbol,
        request.quantity
    )

    register_order(request)

    logger.info(
        "Order registration completed: order_id=%r",
        request.order_id
    )

    prepare_price(request.order_id)

    result = execute_order(request.order_id)

    logger.info(
        "Order result: order_id=%r status=%s",
        result.order_id,
        result.status
    )

    return result

