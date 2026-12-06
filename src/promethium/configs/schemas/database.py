from typing import Optional

from pydantic import Field, SecretStr, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .env import cfg_env
from ..utils import CustomSecret


class ConfigDatabase(BaseSettings):

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=f"/promethium/.config_db_{cfg_env.ENVIRONMENT}",
        env_prefix=f"PM_{cfg_env.ENVIRONMENT}_",
    )

    SQL_HOST: str = Field(
        title="Database host",
        description="Database hostname",
        default="localhost",
    )
    SQL_PORT: int = Field(
        title="Database port",
        description="Database port",
        default=5432,
    )
    SQL_USER: str = Field(
        title="Database user",
        description="Database username",
        default="promethium",
    )
    SQL_PASSWORD: SecretStr = Field(
        title="Database password",
        description="Database password",
        default=SecretStr("promethium"),
    )
    SQL_DATABASE: str = Field(
        title="Database name",
        description="Database name",
        default="promethium",
    )

    @computed_field
    @property
    def SQL_URI(self) -> CustomSecret:
        """Build async database URI."""
        safe = f"postgresql+asyncpg://{self.SQL_USER}:{self.SQL_PASSWORD}@{self.SQL_HOST}:{self.SQL_PORT}/{self.SQL_DATABASE}"
        real = f"postgresql+asyncpg://{self.SQL_USER}:{self.SQL_PASSWORD.get_secret_value()}@{self.SQL_HOST}:{self.SQL_PORT}/{self.SQL_DATABASE}"
        return CustomSecret(real, safe)

    @computed_field
    @property
    def SQL_URI_SYNC(self) -> CustomSecret:
        """Build sync database URI."""
        safe = f"postgresql://{self.SQL_USER}:{self.SQL_PASSWORD}@{self.SQL_HOST}:{self.SQL_PORT}/{self.SQL_DATABASE}"
        real = f"postgresql://{self.SQL_USER}:{self.SQL_PASSWORD.get_secret_value()}@{self.SQL_HOST}:{self.SQL_PORT}/{self.SQL_DATABASE}"
        return CustomSecret(real, safe)

    SQL_PRIMARY_KEY: SecretStr = Field(
        title="Primary secrets encryption key",
        description="Primary encryption key used to encrypt sensitive columns.",
        default=SecretStr(""),
    )
    SQL_FALLBACK_KEY: Optional[SecretStr] = Field(
        title="Fallback secrets encryption key",
        description="Fallback encryption key used for key rotation.",
        default=None
    )
    SQL_POOL_SIZE: int = Field(
        title="Sqlalchemy database pool size",
        description="Size of database connection pool.",
        default=50,
    )
    SQL_MAX_OVERFLOW: int = Field(
        title="Sqlalchemy database max overflow size",
        description="Number of connections that can be created after the connection pool size is reached.",
        default=20,
    )
    SQL_POOL_RECYCLE: int = Field(
        title="Sqlalchemy database pool recycle time",
        description="Seconds after which a pooled connection is replaced when it is next checked out. "
        "Measured from when the connection was opened, not from when it was last used. "
        "Each replacement pays a full reconnect, which is slow when the database is in another "
        "region. -1 never recycles.",
        default=60 * 5,
        ge=-1,
    )
