import os
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from .configs.schemas.database import ConfigDatabase
from .configs.schemas.env import ConfigEnvironment, cfg_env

class Config(BaseSettings):

    model_config = SettingsConfigDict(
        case_sensitive=True,
        env_file=f"/promethium/.config_{cfg_env.ENVIRONMENT}",
    )

    env: ConfigEnvironment = cfg_env
    db: ConfigDatabase = ConfigDatabase()
