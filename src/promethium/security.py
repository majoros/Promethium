"""
Password hashing and session token helpers.

Kept free of manager and route imports so both layers can depend on it.
"""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from . import cfg, exceptions as exp

NOT_AUTHENTICATED = "Not authenticated."
INVALID_LOGIN = "Invalid email or password."

TOKEN_ALGORITHM = "HS256"

password_hasher = PasswordHash((Argon2Hasher(),))

# Verified against when the user does not exist or has no password, so a missing
# account costs the same time as a wrong password.
DUMMY_HASH = password_hasher.hash("promethium-dummy-password")


def hash_password(plain: str) -> str:
    return password_hasher.hash(plain)


def verify_password(plain: str, hashed: str | None) -> bool:
    if hashed is None:
        password_hasher.verify(plain, DUMMY_HASH)
        return False
    return password_hasher.verify(plain, hashed)


async def hash_password_async(plain: str) -> str:
    # Argon2 is CPU heavy; a thread keeps the event loop serving other requests.
    return await asyncio.to_thread(hash_password, plain)


async def verify_password_async(plain: str, hashed: str | None) -> bool:
    return await asyncio.to_thread(verify_password, plain, hashed)


def _signing_key() -> str:
    return cfg.env.SECRET_KEY.get_secret_value()


def create_access_token(user_pid: UUID) -> str:
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_pid),
        "iat": now,
        "exp": now + timedelta(minutes=cfg.env.ACCESS_TOKEN_TTL_MINUTES),
    }
    return jwt.encode(payload, _signing_key(), algorithm=TOKEN_ALGORITHM)


def decode_access_token(token: str) -> UUID:
    try:
        payload = jwt.decode(
            token,
            _signing_key(),
            algorithms=[TOKEN_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
        return UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, TypeError) as err:
        raise exp.PromethiumAuthError(NOT_AUTHENTICATED, "Auth") from err
