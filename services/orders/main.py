
import logging

from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException
from pydantic import EmailStr

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Order
from .schemas import OrderCreate, OrderResponse
from .service import process_order
from services.common.logging_utils import install_http_logging


@asynccontextmanager
async def lifespan(app: FastAPI):

    Base.metadata.create_all(bind=engine)

    try:
        yield

    finally:
        engine.dispose()


app = FastAPI(
    title="Orders Service",
    lifespan=lifespan
)

install_http_logging(app, "orders")

@app.get("/health")
def health_check():

    return {
        "service": "orders",
        "status": "ok"
    }


# Inserimento di un ordine
@app.post(
    "/orders",
    response_model=OrderResponse
)
def create_order(request: OrderCreate):

    return process_order(request)


# Consultazione di un singolo ordine
@app.get(
    "/orders/{order_id}",
    response_model=OrderResponse
)
def get_order(
    order_id: str,
    db: Session = Depends(get_db)
):

    order = db.get(Order, order_id)

    if order is None:

        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return OrderResponse.model_validate(order)


# Storico degli ordini di un utente
@app.get(
    "/orders",
    response_model=list[OrderResponse]
)
def get_user_orders(
    email: EmailStr,
    db: Session = Depends(get_db)
):

    statement = select(Order).where(
        Order.email == email
    ).order_by(
        Order.created_at.desc()
    )

    orders = db.scalars(statement).all()

    return [
        OrderResponse.model_validate(order)
        for order in orders
    ]
