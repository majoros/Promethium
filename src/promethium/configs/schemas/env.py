import os
from typing import Optional

from loguru import logger
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ...constants import EnvironmentTypes

# Only ever used when PM_ENV_ENVIRONMENT=DEV is set explicitly and PM_ENV_SECRET_KEY is unset.
DEV_SECRET_KEY = "promethium-dev-only-secret-key-change-me"


class ConfigEnvironment(BaseSettings):
    """Environment settings for promethium."""
    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file="/promethium/.env",
        env_prefix="PM_ENV_",
        use_enum_values=True,
    )

    LOG_LEVEL: str = Field(
        title="Log level",
        description="Logging level",
        default="INFO"
    )
    DEBUG: bool = Field(
        title="Debug",
        description="Enable debug mode",
        default=False
    )
    TESTING: bool = Field(
        title="Testing",
        description="Enable testing mode",
        default=False
    )
    ENVIRONMENT: EnvironmentTypes = Field(
        title="Environment",
        description="The environment type to use. A missing value means PROD; set DEV explicitly for local development.",
        default=EnvironmentTypes.PROD
    )
    BASE_DIR: str = Field(
        title="Base directory",
        description="The base directory to of the project. Should almost never manually set.",
        default=os.path.dirname(os.path.join(os.path.abspath(__file__), '../..')),
    )
    SECRET_KEY: Optional[SecretStr] = Field(
        title="Secret key",
        description="HS256 signing key for session tokens. Required outside DEV.",
        default=None,
    )
    ACCESS_TOKEN_TTL_MINUTES: int = Field(
        title="Access token TTL minutes",
        description="Lifetime of a session token and its cookie, in minutes.",
        default=720,
        gt=0,
    )
    COOKIE_NAME: str = Field(
        title="Cookie name",
        description="Name of the session cookie.",
        default="promethium_session",
    )
    COOKIE_SECURE: Optional[bool] = Field(
        title="Cookie secure",
        description="Send the session cookie over HTTPS only. Defaults to True outside DEV.",
        default=None,
    )

    @model_validator(mode="after")
    def apply_auth_defaults(self) -> "ConfigEnvironment":
        is_dev = self.ENVIRONMENT == EnvironmentTypes.DEV
        if self.SECRET_KEY is None:
            if not is_dev:
                raise ValueError("PM_ENV_SECRET_KEY is required outside DEV")
            logger.warning("PM_ENV_SECRET_KEY is not set; using the DEV-only default signing key")
            self.SECRET_KEY = SecretStr(DEV_SECRET_KEY)
        if self.COOKIE_SECURE is None:
            self.COOKIE_SECURE = not is_dev
        return self


cfg_env = ConfigEnvironment()
