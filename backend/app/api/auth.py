"""Authentication & user profile API endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload

from app.core.security import create_access_token, get_current_user, verify_password
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/api/auth", tags=["auth"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str


class UserProfileResponse(BaseModel):
    id: int
    username: str
    email: str | None
    role: str
    is_active: bool


@router.post("/login", response_model=TokenResponse)
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Authenticate user with username & password and issue a JWT token."""
    user = (
        db.query(User)
        .options(joinedload(User.role))
        .filter(User.username == form_data.username)
        .first()
    )
    if user is None or not user.is_active or not verify_password(form_data.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(user)
    return TokenResponse(
        access_token=token,
        username=user.username,
        role=user.role.name if user.role else "viewer",
    )


@router.get("/me", response_model=UserProfileResponse)
def me(current_user: Annotated[User, Depends(get_current_user)]) -> UserProfileResponse:
    """Return the currently authenticated user's profile and RBAC role."""
    return UserProfileResponse(
        id=current_user.id,
        username=current_user.username,
        email=current_user.email,
        role=current_user.role.name if current_user.role else "viewer",
        is_active=current_user.is_active,
    )
