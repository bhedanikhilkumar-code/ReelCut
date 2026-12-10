"""ReelCut FastAPI entrypoint."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.jobs import music_router
from app.api.jobs import router as jobs_router
from app.api.instagram import router as instagram_router
from app.api.youtube import router as youtube_router
from app.core.config import settings


STATIC_DIR = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Turn long YouTube videos into vertical Shorts with captions.",
    )
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    app.include_router(health_router)
    app.include_router(jobs_router)
    app.include_router(music_router)
    app.include_router(youtube_router)
    app.include_router(instagram_router)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
