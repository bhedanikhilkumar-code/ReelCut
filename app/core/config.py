"""Application settings, loaded from environment variables or a .env file."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="REELCUT_")

    app_name: str = "ReelCut"
    version: str = "0.8.0"
    storage_dir: Path = Path("storage")
    whisper_model: str = "small"
    default_language: str = "hi"  # hi, gu, en

    # Optional LLM for highlight picking + titles (any OpenAI-compatible API:
    # Ollama http://localhost:11434/v1, OpenAI, Groq, Gemini's OpenAI endpoint ...)
    llm_base_url: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "qwen2.5:7b"
    llm_timeout: float = 120.0

    # Limits (0 = no limit). Generous defaults: long podcasts are big files.
    max_upload_mb: int = 20480  # video uploads to /jobs/upload
    max_asset_mb: int = 1024  # music, fonts and media library files
    ffmpeg_timeout: float = 7200  # seconds one FFmpeg run may take before it is stopped
    probe_timeout: float = 60  # ffprobe and other quick checks
    download_socket_timeout: float = 60  # yt-dlp gives up on a silent connection after this
    max_jobs: int = 0  # jobs that may analyse / render at the same time; more wait in line (0 = no cap)

    log_level: str = "WARNING"  # DEBUG, INFO, WARNING, ERROR
    log_format: str = "text"  # "text" or "json" (one object per line)

    # Public address of this server, only needed for Instagram Login tokens
    # (Meta fetches the clip from <public_url>/jobs/<id>/clips/<n>/video).
    public_url: str | None = None

    # Pro: integrations (all optional)
    api_key: str | None = None  # other devices/apps must send it; this computer never needs it
    users: str | None = None  # "name:password,name2:password2" for teammates on your network
    webhook_url: str | None = None  # POSTed when any job finishes (Zapier, Make, n8n ...)
    pexels_key: str | None = None  # free key from pexels.com/api for stock B-roll
    image_base_url: str | None = None  # OpenAI-compatible images API for AI B-roll (defaults to the LLM one)
    image_api_key: str | None = None
    image_model: str = "gpt-image-1"
    piper_model: str | None = None  # path to a Piper voice .onnx for AI voiceover


settings = Settings()
