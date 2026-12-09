
from decimal import Decimal

from sqlalchemy import String, Integer, Numeric
from sqlalchemy import ForeignKey, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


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
