"""ReelCut FastAPI entrypoint."""
from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.core.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Turn long YouTube videos into vertical Shorts with captions.",
    )
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    app.include_router(health_router)
    app.include_router(jobs_router)
    return app


app = create_app()
