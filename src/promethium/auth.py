"""
Request authentication and authorisation dependencies.

This module imports the managers; managers must never import it (they use
promethium.security instead) or the import becomes circular.
"""

import inspect
from typing import Optional

from fastapi import Depends, Response
from fastapi.security import APIKeyCookie
from sqlalchemy.ext.asyncio import AsyncSession

from . import cfg, exceptions as exp, schemas as s
from .database.engine import get_db
from .managers.users import RolePolicy, UserManager, policy_for
from .security import NOT_AUTHENTICATED, decode_access_token

FORBIDDEN = "You do not have permission to perform this action."

cookie_scheme = APIKeyCookie(
    name=cfg.env.COOKIE_NAME,
    scheme_name="SessionCookie",
    auto_error=False,
    description="Session cookie set by POST /api/v1/auth/login.",
)


async def current_user(
    token: Optional[str] = Depends(cookie_scheme),
    db: AsyncSession = Depends(get_db),
) -> s.User:
    """The signed-in, enabled user behind the session cookie; otherwise 401."""
    if not token:
        raise exp.PromethiumAuthError(NOT_AUTHENTICATED, "Auth")
    pid = decode_access_token(token)
    try:
        user = await UserManager(db).get_by_pid(pid)
    except exp.PromethiumNotFoundError as err:
        raise exp.PromethiumAuthError(NOT_AUTHENTICATED, "Auth") from err
    if user is None or not user.enabled:
        raise exp.PromethiumAuthError(NOT_AUTHENTICATED, "Auth")
    return user


def forbid_unless(allowed: bool, message: str = FORBIDDEN) -> None:
    if not allowed:
        raise exp.PromethiumForbiddenError(message, "Auth")


def require(method_name: str):
    """Dependency factory: the signed-in user whose role policy method returns True; otherwise 403."""

    method = getattr(RolePolicy, method_name, None)
    if not callable(method) or len(inspect.signature(method).parameters) != 1:
        raise ValueError(f"RolePolicy has no argument-free method {method_name!r}")

    async def dependency(user: s.User = Depends(current_user)) -> s.User:
        forbid_unless(getattr(policy_for(user), method_name)())
        return user

    return dependency


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=cfg.env.COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=cfg.env.COOKIE_SECURE,
        path="/",
        max_age=cfg.env.ACCESS_TOKEN_TTL_MINUTES * 60,
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=cfg.env.COOKIE_NAME,
        path="/",
        httponly=True,
        samesite="lax",
        secure=cfg.env.COOKIE_SECURE,
    )
