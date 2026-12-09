
from decimal import Decimal

from sqlalchemy import String, Integer, Numeric
from sqlalchemy import ForeignKey, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base

from datetime import date
from sqlalchemy import Date


# Tabella dei portafogli
class Portfolio(Base):

    __tablename__ = "portfolios"

    email: Mapped[str] = mapped_column(
        String(255),
        primary_key=True
    )

    cash: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False,
        default=Decimal("10000.00")
    )

    __table_args__ = (
        CheckConstraint("cash >= 0"),
    )


# Tabella delle azioni possedute
class Position(Base):

    __tablename__ = "positions"

    email: Mapped[str] = mapped_column(
        String(255),
        ForeignKey("portfolios.email"),
        primary_key=True
    )

    symbol: Mapped[str] = mapped_column(
        String(32),
        primary_key=True
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    __table_args__ = (
        CheckConstraint("quantity >= 0"),
    )

# Tabella degli ordini elaborati
class AppliedOrder(Base):

    __tablename__ = "applied_orders"

    order_id: Mapped[str] = mapped_column(
        String(64),
        primary_key=True
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    symbol: Mapped[str] = mapped_column(
        String(32),
        nullable=False
    )

    side: Mapped[str] = mapped_column(
        String(4),
        nullable=False
    )

    quantity: Mapped[int] = mapped_column(
        Integer,
        nullable=False
    )

    price: Mapped[Decimal] = mapped_column(
        Numeric(20, 6),
        nullable=False
    )

    price_date: Mapped[date] = mapped_column(
        Date,
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False
    )

    message: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )
