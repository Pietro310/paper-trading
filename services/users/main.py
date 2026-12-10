
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, Response
from pydantic import EmailStr
from sqlalchemy import delete
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from .database import Base, engine, get_db
from .models import User
from .schemas import UserCreate, UserResponse, UserExists

from services.common.logging_utils import install_http_logging

# Operazioni di avvio e spegnimento del servizio
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)# Crea le tabelle mancanti definite in models.py (ma non aggiorna quelle già esistenti).

    try:
        yield # FastAPI rimane in esecuzione e riceve le richieste HTTP.
    finally:
        engine.dispose() # Vengono rilasciate le connessioni inutilizzate gestite dall'engine.


# Creazione dell'applicazione FastAPI
app = FastAPI(
    title="Users Service",
    lifespan=lifespan
)

install_http_logging(app, "users")

# Questa funzione verifica che il servizio sia raggiungibile.
@app.get("/health")
def health_check():
    return {
        "service": "users",
        "status": "ok"
    }

# Endpoint per la registrazione di un nuovo utente.
@app.post("/users", response_model=UserResponse, status_code=201) #Indica che l'endpoint riceve richieste POST, restituisce dati conformi allo schema UserResponse e, in caso di successo, restituisce il codice HTTP 201 Created. 
def create_user(
    user: UserCreate,
    db: Session = Depends(get_db)
):
    # Creazione dell'oggetto da salvare
    new_user = User(email=user.email)

    try:
        db.add(new_user)
        db.commit()

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="User already exists"
        )

    return UserResponse(email=user.email)

# Endpoint per la verifica dell'esistenza di un utente.
@app.get("/users/{email}/exists", response_model=UserExists)
def user_exists(
    email: EmailStr,
    db: Session = Depends(get_db)
):
    user = db.get(User, email)

    return UserExists(exists=user is not None)

# Endpoint per la cancellazione di un utente.
@app.delete("/users/{email}", status_code=204)
def delete_user(
    email: EmailStr,
    db: Session = Depends(get_db)
):
    statement = delete(User).where(User.email == email)

    db.execute(statement)
    db.commit()

    return Response(status_code=204)

