
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


# Indirizzo del database
DATABASE_URL = os.environ["DATABASE_URL"]

# Configurazione della connessione
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True
)

# Factory per creare le sessioni nel db
SessionLocal = sessionmaker(bind=engine)


# Classe base per i modelli del database
class Base(DeclarativeBase):
    pass


# Fornisce una sessione per ogni richiesta
def get_db():
    with SessionLocal() as db:
        yield db
