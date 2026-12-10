
from datetime import date
from decimal import Decimal

from sqlalchemy import String, Numeric, Date, BigInteger
from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


# Titoli seguiti dagli utenti
class Watchlist(Base):

    __tablename__ = "watchlist"

    email: Mapped[str] = mapped_column(
        String(255),
        primary_key=True
    )

    symbol: Mapped[str] = mapped_column(
        String(32),
        primary_key=True
    )


# Prezzi giornalieri dei titoli
class DailyPrice(Base):

    __tablename__ = "daily_prices"

    symbol: Mapped[str] = mapped_column(
        String(32),
        primary_key=True
    )

    price_date: Mapped[date] = mapped_column(
        Date,
        primary_key=True
    )

    open: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False
    )

    high: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False
    )

    low: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False
    )

    close: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False
    )

    volume: Mapped[int] = mapped_column(
        BigInteger,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint("open > 0"), #Prezzo di apertura
        CheckConstraint("high > 0"), #Prezzo massimo
        CheckConstraint("low > 0"), #Prezzo minimo
        CheckConstraint("close > 0"), #Prezzo di chiusura
        CheckConstraint("volume >= 0"), #Volume
    )
