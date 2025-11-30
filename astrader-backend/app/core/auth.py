"""
Authentication middleware and dependencies.
Verifies Supabase JWT tokens and extracts user information.
"""

from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from app.core.config import settings
from app.core.supabase import supabase

# Security scheme for Bearer token
security = HTTPBearer()


class TokenPayload:
    """Parsed JWT token payload."""

    def __init__(self, payload: dict):
        self.sub = payload.get("sub")  # User ID
        self.email = payload.get("email")
        self.phone = payload.get("phone")
        self.role = payload.get("role", "authenticated")
        self.aud = payload.get("aud")
        self.exp = payload.get("exp")


def verify_token(token: str) -> TokenPayload:
    """
    Verify and decode a Supabase JWT token.

    Args:
        token: The JWT token string

    Returns:
        TokenPayload with decoded claims

    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated"
        )
        return TokenPayload(payload)
    except JWTError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> dict:
    """
    FastAPI dependency to get the current authenticated user.

    Returns:
        User profile dict from database

    Raises:
        HTTPException: If not authenticated or user not found
    """
    token_payload = verify_token(credentials.credentials)

    if not token_payload.sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing user ID",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Fetch user profile from database
    response = supabase.table("user_profiles").select("*").eq(
        "id", token_payload.sub
    ).single().execute()

    if not response.data:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User profile not found"
        )

    return response.data


async def get_current_active_user(
    current_user: dict = Depends(get_current_user)
) -> dict:
    """
    FastAPI dependency to get current user and verify they're active.

    Returns:
        User profile dict if active

    Raises:
        HTTPException: If user is suspended or blocked
    """
    if current_user.get("status") == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended"
        )

    if current_user.get("status") == "blocked":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is blocked"
        )

    return current_user


async def get_admin_user(
    current_user: dict = Depends(get_current_active_user)
) -> dict:
    """
    FastAPI dependency to verify the current user is an admin.

    Returns:
        User profile dict if admin

    Raises:
        HTTPException: If user is not an admin
    """
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )

    return current_user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(
        HTTPBearer(auto_error=False)
    )
) -> Optional[dict]:
    """
    FastAPI dependency to optionally get the current user.

    Returns None if no valid token is provided instead of raising an error.
    Useful for endpoints that work for both authenticated and anonymous users.
    """
    if not credentials:
        return None

    try:
        token_payload = verify_token(credentials.credentials)
        if not token_payload.sub:
            return None

        response = supabase.table("user_profiles").select("*").eq(
            "id", token_payload.sub
        ).single().execute()

        return response.data if response.data else None
    except HTTPException:
        return None
