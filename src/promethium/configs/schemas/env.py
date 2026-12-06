import os
from typing import Optional

from pydantic import SecretStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from ...constants import EnvironmentTypes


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
        description="The environment type to use.",
        default=EnvironmentTypes.DEV
    )
    BASE_DIR: str = Field(
        title="Base directory",
        description="The base directory to of the project. Should almost never manually set.",
        default=os.path.dirname(os.path.join(os.path.abspath(__file__), '../..')),
    )

cfg_env = ConfigEnvironment()
