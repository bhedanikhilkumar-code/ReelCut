"""Application settings, loaded from environment variables or a .env file."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="REELCUT_")

    app_name: str = "ReelCut"
    version: str = "0.1.0"
    storage_dir: Path = Path("storage")
    whisper_model: str = "small"
    default_language: str = "hi"  # hi, gu, en


settings = Settings()
