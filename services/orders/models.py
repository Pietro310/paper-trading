
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import String, Integer, Numeric
from sqlalchemy import Date, DateTime, func
from sqlalchemy import CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Order(Base):

    __tablename__ = "orders"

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

    price: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6),
        nullable=True
    )

    price_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True
    )

    status: Mapped[str] = mapped_column(
        String(16),
        default="PENDING",
        nullable=False
    )

    message: Mapped[str] = mapped_column(
        String(255),
        default="",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint("quantity > 0"),
        CheckConstraint("price > 0"),
        CheckConstraint("side IN ('BUY', 'SELL')"),
        CheckConstraint(
            "status IN ('PENDING', 'EXECUTED', 'REJECTED')"
        ),
    )
