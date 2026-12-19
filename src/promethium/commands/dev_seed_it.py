"""
Reset the development database and load the sample data.

    python -m promethium.commands.dev_seed_it

Refuses to run outside DEV, BUILD and TEST because it drops every table first.
"""

import asyncio
import os
import sys
import time

from alembic import command
from alembic.config import Config
from loguru import logger
from sqlalchemy import text

from promethium import cfg
from promethium.configs.seeds import local_dev_data as ldd, seed_it
from promethium.constants import EnvironmentTypes as et
from promethium.database import models  # noqa: F401  registers every table on the metadata
from promethium.database.engine import SessionLocal, engine

SEEDABLE_ENVIRONMENTS = (et.DEV, et.BUILD, et.TEST)


async def drop_tables() -> None:
    logger.info("Dropping all tables...")
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        )
        # CASCADE also removes the enum types SQLAlchemy created for the schemas.
        await conn.execute(text("DROP SCHEMA public CASCADE;"))
        await conn.execute(text("CREATE SCHEMA public;"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO public;"))
    logger.info("Dropped all tables")


def run_migrations() -> None:
    ini = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "alembic.ini")
    command.upgrade(Config(ini), "head")


async def create_tables() -> None:
    logger.info("Running migrations to head...")
    # env.py starts its own event loop, so run it off the loop we are on.
    await asyncio.to_thread(run_migrations)
    logger.info("Migrations complete")


async def init_models() -> None:
    start = time.time()
    logger.info(f"Seeding {cfg.env.ENVIRONMENT} database")
    logger.info(f"Database URI: {cfg.db.SQL_URI}")

    await drop_tables()
    await create_tables()

    async with SessionLocal() as db:
        await seed_it(db)
        await db.commit()

    await engine.dispose()
    logger.info(f"Database seeding completed in {time.time() - start:.1f}s")
    log_dev_logins()


def log_dev_logins() -> None:
    # Dev-only output: the seeded accounts share a development password.
    first_by_role: dict[str, str] = {}
    for row in ldd.users:
        first_by_role.setdefault(row["role"], row["email"])
    for role, email in first_by_role.items():
        logger.info(f"Dev login ({role}): {email} / {ldd.DEV_PASSWORD}")


def main() -> int:
    if cfg.env.ENVIRONMENT not in SEEDABLE_ENVIRONMENTS:
        logger.error(f"Environment {cfg.env.ENVIRONMENT} can not be seeded.")
        return 2
    asyncio.run(init_models())
    return 0


if __name__ == "__main__":
    sys.exit(main())
