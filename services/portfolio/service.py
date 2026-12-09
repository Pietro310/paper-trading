
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import Portfolio, Position, AppliedOrder
from .schemas import OrderRequest, OrderResponse


MAX_QUANTITY = 2147483647
MAX_CASH = Decimal("99999999999999.999999")

# eccezione personalizzata per un eventuale riutilizzo di un order_id già presente nel database 
class OrderConflictError(Exception):
    pass


# Acquisto di azioni
def buy(
    db: Session,
    portfolio: Portfolio,
    order: OrderRequest
):

    total = order.price * order.quantity

    # Controllo del saldo disponibile
    if portfolio.cash < total:
        return "REJECTED", "Insufficient cash"

    # Ricerca della posizione
    position = db.get(
        Position,
        (order.email, order.symbol)
    )

    # Controllo del limite della colonna Integer
    if position is not None:
        if position.quantity + order.quantity > MAX_QUANTITY:
            return "REJECTED", "Quantity limit exceeded"

    # Se il titolo non è ancora posseduto
    if position is None:

        position = Position(
            email=order.email,
            symbol=order.symbol,
            quantity=order.quantity
        )

        db.add(position)

    else:
        position.quantity += order.quantity

    # Aggiornamento del saldo
    portfolio.cash -= total

    return "EXECUTED", "Buy order executed"


# Vendita di azioni
def sell(
    db: Session,
    portfolio: Portfolio,
    order: OrderRequest
):

    # Ricerca della posizione
    position = db.get(
        Position,
        (order.email, order.symbol)
    )

    # Controllo delle azioni possedute
    if position is None:
        return "REJECTED", "Position not found"

    if position.quantity < order.quantity:
        return "REJECTED", "Insufficient shares"

    # Calcolo del ricavo
    total = order.price * order.quantity

    # Controllo del limite della colonna Numeric
    if portfolio.cash + total > MAX_CASH:
        return "REJECTED", "Cash limit exceeded"

    # Aggiornamento della posizione
    position.quantity -= order.quantity

    # Aggiornamento del saldo
    portfolio.cash += total

    # Se non rimangono azioni, eliminiamo la posizione
    if position.quantity == 0:
        db.delete(position)

    return "EXECUTED", "Sell order executed"


# Applicazione di un ordine
def apply_order(order: OrderRequest) -> OrderResponse:

    with SessionLocal.begin() as db:

        # Tentativo di registrare l'identificativo dell'ordine nella tabella applied_orders
        statement = insert(AppliedOrder).values(
            order_id=order.order_id,
            email=order.email,
            symbol=order.symbol,
            side=order.side,
            quantity=order.quantity,
            price=order.price,
            price_date=order.price_date,
            status="PENDING",
            message=""
        ).on_conflict_do_nothing(           #idempotenza
            index_elements=["order_id"]
        ).returning(AppliedOrder.order_id)

        inserted_id = db.scalar(statement)  #controllo se l'ordine è stato inserito o meno

        # Recupero dell'ordine
        saved_order = db.get(
            AppliedOrder,
            order.order_id
        )

        # Se l'ordine era già stato elaborato
        if inserted_id is None:

            # Verifica che i dati siano gli stessi
            if (
                saved_order.email != order.email
                or saved_order.symbol != order.symbol
                or saved_order.side != order.side
                or saved_order.quantity != order.quantity
                or saved_order.price != order.price
                or saved_order.price_date != order.price_date
            ):
                raise OrderConflictError(
                    "Order ID already used with different data"
                )

            return OrderResponse(
                order_id=saved_order.order_id,
                status=saved_order.status,
                message=saved_order.message
            )

        # Ricerca e blocco del portafoglio
        statement = select(Portfolio).where(
            Portfolio.email == order.email
        ).with_for_update()

        portfolio = db.scalar(statement)

        # Applicazione dell'ordine
        if portfolio is None:

            status = "REJECTED"
            message = "Portfolio not found"

        elif order.side == "BUY":

            status, message = buy(
                db, portfolio, order
            )

        else:

            status, message = sell(
                db, portfolio, order
            )

        # Memorizzazione dell'esito definitivo
        saved_order.status = status
        saved_order.message = message

        return OrderResponse(
            order_id=order.order_id,
            status=status,
            message=message
        )

