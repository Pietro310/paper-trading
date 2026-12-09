
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class User(Base):

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(
        String(255),
        primary_key=True
    )
