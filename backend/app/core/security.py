"""JWT authentication, bcrypt password hashing, and RBAC dependencies."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Query, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session, joinedload

from app.core.config import AppSettings
from app.db.models import User
from app.db.session import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)


def hash_password(password: str) -> str:
    """Hash a plaintext password using bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user: User, settings: AppSettings | None = None) -> str:
    """Create a signed JWT access token for an authenticated user."""
    cfg = settings or AppSettings.from_env()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "username": user.username,
        "role": user.role.name if user.role else "viewer",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=cfg.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, cfg.jwt_secret_key, algorithm=cfg.jwt_algorithm)


def decode_token(token: str, settings: AppSettings | None = None) -> dict:
    """Decode and validate a JWT access token."""
    cfg = settings or AppSettings.from_env()
    try:
        return jwt.decode(token, cfg.jwt_secret_key, algorithms=[cfg.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def _resolve_user_from_token(token: str | None, db: Session) -> User:
    if os.getenv("SENTINEL_DISABLE_LOGIN", "0") == "1":
        local_admin = (
            db.query(User)
            .options(joinedload(User.role))
            .filter(User.is_active.is_(True))
            .order_by(User.id)
            .first()
        )
        if local_admin is not None:
            return local_admin

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject.",
        )
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.id == int(user_id), User.is_active.is_(True))
        .first()
    )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found or inactive.",
        )
    return user


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """FastAPI dependency returning the authenticated active user."""
    return _resolve_user_from_token(token, db)


def get_current_user_optional_query(
    bearer_token: Annotated[str | None, Depends(oauth2_scheme)],
    token: Annotated[str | None, Query()] = None,
    db: Annotated[Session, Depends(get_db)] = ...,
) -> User:
    """Allow JWT via Authorization header OR ?token= query param (for <img> / WebSocket)."""
    return _resolve_user_from_token(bearer_token or token, db)


def require_roles(*allowed_roles: str):
    """Dependency factory enforcing RBAC role membership."""

    def _checker(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        role_name = current_user.role.name if current_user.role else ""
        if role_name not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return current_user

    return _checker
