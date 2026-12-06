import re
from typing import AsyncGenerator

from .. import cfg

from loguru import logger
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declared_attr, DeclarativeBase
from sqlalchemy.pool import StaticPool

from ..constants import EnvironmentTypes

def camel_to_snake(camel_case_str: str) -> str:
    # Insert underscores before each uppercase letter, except if the uppercase letter is preceded by another uppercase letter.
    camel_case_str = re.sub(r'([a-z0-9])([A-Z])', r'\1_\2', camel_case_str)
    camel_case_str = re.sub(r'([A-Z]+)([A-Z][a-z])', r'\1_\2', camel_case_str)  # Handle cases like IPAddress -> IP_address
    camel_case_str = re.sub(r'([a-z])([A-Z])', r'\1_\2', camel_case_str)  # Ensure camelCase->snake_case
    camel_case_str = camel_case_str.lower()  # Convert to lowercase
    return camel_case_str

class PromethiumBase(DeclarativeBase):
    """SQLAlchemy Declarative Base for Promethium models."""

    @declared_attr.directive
    def __tablename__(cls) -> str:
        return camel_to_snake(cls.__name__)

async def get_db() -> AsyncGenerator[AsyncSession, None]:

    async with SessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


logger.info(f"Creating async engine with SQL URI: {cfg.db.SQL_URI}")

if cfg.env.TESTING and cfg.env.ENVIRONMENT in (
    EnvironmentTypes.DEV,
    EnvironmentTypes.BUILD,
    EnvironmentTypes.TEST,
):
    engine = create_async_engine(
        cfg.db.SQL_URI.get_secret_value(),
        poolclass=StaticPool,
        echo=cfg.env.DEBUG,
    )
else:
    engine = create_async_engine(
        cfg.db.SQL_URI.get_secret_value(),
        pool_size=cfg.db.SQL_POOL_SIZE,
        max_overflow=cfg.db.SQL_MAX_OVERFLOW,
        pool_recycle=cfg.db.SQL_POOL_RECYCLE,
        pool_pre_ping=True,
        pool_use_lifo=True,
        echo=cfg.env.DEBUG,
    )

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)
