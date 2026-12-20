"""
Create the first admin user, or reset an existing user's password.

    python -m promethium.commands.bootstrap_admin --email <email> [--first-name X] [--last-name Y]

Works in every environment. Set PM_ENV_BOOTSTRAP_PASSWORD to skip the prompt.
An existing user keeps its role and names; it gets the new password and is enabled.
"""

import argparse
import asyncio
import getpass
import os
import sys
from typing import Callable, Optional

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from promethium import schemas as s
from promethium.database.engine import SessionLocal, engine
from promethium.managers import UserManager


async def bootstrap_admin(db: AsyncSession, email: str, password: str, first_name: str, last_name: str) -> str:
    """Create the admin or update the existing user. Returns "created" or "updated"."""
    um = UserManager(db)
    existing = await um.get_by_email(email)
    if existing is None:
        await um.create(
            s.UserCreate(
                email=email,
                first_name=first_name,
                last_name=last_name,
                role=s.UserRoles.ADMIN,
                enabled=True,
                password=password,
            )
        )
        logger.info(f"Created admin user {email}")
        return "created"
    await um.update(existing.pid, s.UserUpdate(enabled=True, password=password))
    logger.info(f"Updated existing user {email}: password set, account enabled")
    return "updated"


def parse_args(argv: Optional[list[str]]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create the first admin user or reset a password.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--first-name", default="Admin")
    parser.add_argument("--last-name", default="User")
    return parser.parse_args(argv)


def read_password() -> Optional[str]:
    password = os.environ.get("PM_ENV_BOOTSTRAP_PASSWORD")
    if password:
        return password
    password = getpass.getpass("Password: ")
    if getpass.getpass("Confirm password: ") != password:
        print("Error: passwords do not match.", file=sys.stderr)
        return None
    return password


async def amain(argv: Optional[list[str]] = None, session_factory: Optional[Callable] = None) -> int:
    args = parse_args(argv)
    password = read_password()
    if password is None:
        return 2
    if len(password) < s.PASSWORD_MIN_LENGTH:
        print(f"Error: password must be at least {s.PASSWORD_MIN_LENGTH} characters.", file=sys.stderr)
        return 2
    async with (session_factory or SessionLocal)() as db:
        result = await bootstrap_admin(db, args.email, password, args.first_name, args.last_name)
        await db.commit()
    print(f"User {args.email} {result}.")
    return 0


async def run(argv: Optional[list[str]]) -> int:
    try:
        return await amain(argv)
    finally:
        await engine.dispose()


def main(argv: Optional[list[str]] = None) -> int:
    return asyncio.run(run(argv))


if __name__ == "__main__":
    sys.exit(main())
