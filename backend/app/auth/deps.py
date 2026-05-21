"""FastAPI dependencies for auth: backend, fastapi_users instance, current_user, require_admin."""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import (
    AuthenticationBackend,
    CookieTransport,
    JWTStrategy,
)

from app.auth.manager import get_user_manager
from app.auth.models import User, UserRole
from app.core.settings import get_settings

SESSION_LIFETIME_SECONDS = 60 * 60 * 24 * 7  # 7 days


cookie_transport = CookieTransport(
    cookie_name="clinlit_session",
    cookie_max_age=SESSION_LIFETIME_SECONDS,
    cookie_httponly=True,
    cookie_secure=get_settings().environment == "production",
    cookie_samesite="lax",
)


def get_jwt_strategy() -> JWTStrategy:
    return JWTStrategy(
        secret=get_settings().secret_key.get_secret_value(),
        lifetime_seconds=SESSION_LIFETIME_SECONDS,
    )


auth_backend = AuthenticationBackend(
    name="cookie-jwt",
    transport=cookie_transport,
    get_strategy=get_jwt_strategy,
)

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])

current_active_user = fastapi_users.current_user(active=True)


CurrentUser = Annotated[User, Depends(current_active_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN.value:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="admin required")
    return user
