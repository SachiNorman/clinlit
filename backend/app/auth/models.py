"""User SQLAlchemy model. Backs fastapi-users SQLAlchemy adapter."""

from enum import StrEnum

from fastapi_users.db import SQLAlchemyBaseUserTableUUID
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class UserRole(StrEnum):
    USER = "user"
    ADMIN = "admin"


class User(SQLAlchemyBaseUserTableUUID, Base):
    """fastapi-users base provides id (UUID), email, hashed_password, is_active, is_superuser, is_verified."""  # noqa: E501

    __tablename__ = "user"

    role: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=UserRole.USER.value,
        server_default=UserRole.USER.value,
    )
