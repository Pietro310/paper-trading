
import os
import httpx

from decimal import Decimal
from urllib.parse import quote
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from pydantic import EmailStr
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .database import Base, engine, get_db
from .models import Portfolio, Position
from .schemas import PortfolioCreate, PortfolioResponse
from .schemas import PositionResponse

from .grpc_server import start_grpc_server
from services.common.logging_utils import (
    install_http_logging,
    get_request_id
)


# Indirizzo del microservizio users
USERS_URL = os.environ["USERS_URL"]

# Capitale iniziale
INITIAL_CASH = Decimal("10000.00")



@asynccontextmanager
async def lifespan(app: FastAPI):

    # Creazione delle tabelle mancanti
    Base.metadata.create_all(bind=engine)

    # Avvio del server gRPC
    grpc_server = start_grpc_server()

    try:
        yield

    finally:

        # Arresto del server gRPC
        grpc_server.stop(5).wait()

        # Rilascio delle connessioni
        engine.dispose()


app = FastAPI(
    title="Portfolio Service",
    lifespan=lifespan
)

install_http_logging(app, "portfolio")

@app.get("/health")
def health_check():
    return {
        "service": "portfolio",
        "status": "ok"
    }


# Verifica se l'utente esiste nel microservizio users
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

        data = response.json() # converti il json in un dizionario Python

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


@app.post(
    "/portfolios",
    response_model=PortfolioResponse,
    status_code=201
)
def create_portfolio(
    request: PortfolioCreate,
    db: Session = Depends(get_db)
):

    # Verifica che l'utente sia registrato
    if not check_user_exists(request.email):
        raise HTTPException(
            status_code=404,
            detail="User not found"
        )

    # Creazione del portafoglio
    portfolio = Portfolio(
        email=request.email,
        cash=INITIAL_CASH
    )

    try:
        db.add(portfolio)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Portfolio already exists"
        )

    return PortfolioResponse(
        email=request.email,
        cash=INITIAL_CASH,
        positions=[] # Indica che il nuovo portafoglio non contiene ancora azioni.
    )


@app.get(
    "/portfolios/{email}",
    response_model=PortfolioResponse
)
def get_portfolio(
    email: EmailStr,
    db: Session = Depends(get_db)
):

    # Ricerca del portafoglio
    portfolio = db.get(
    Portfolio,
    email,
    with_for_update={"read": True}
)

    if portfolio is None:
        raise HTTPException(
            status_code=404,
            detail="Portfolio not found"
        )

    # Ricerca delle posizioni dell'utente
    statement = select(Position).where(
        Position.email == email
    )

    positions = db.scalars(statement).all()

    # Conversione delle posizioni nello schema Pydantic
    position_list = []

    for position in positions:
        position_list.append(
            PositionResponse(
                symbol=position.symbol,
                quantity=position.quantity
            )
        )

    return PortfolioResponse(
        email=portfolio.email,
        cash=portfolio.cash,
        positions=position_list
    )

