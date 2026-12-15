"""ReelCut FastAPI entrypoint."""
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.health import router as health_router
from app.api.instagram import router as instagram_router
from app.api.jobs import (
    accounts_router,
    fonts_router,
    media_router,
    music_router,
    presets_router,
    reddit_router,
    schedule_router,
    share_router,
    watch_router,
)
from app.api.jobs import router as jobs_router
from app.api.youtube import router as youtube_router
from app.core.config import settings

STATIC_DIR = Path(__file__).parent / "static"

# Windows reads MIME types from the registry, which often lacks these, so
# fonts and SVGs would be served as application/octet-stream.
for _type, _ext in (
    ("font/woff2", ".woff2"),
    ("font/woff", ".woff"),
    ("image/svg+xml", ".svg"),
    ("text/css", ".css"),
    ("application/javascript", ".js"),
):
    mimetypes.add_type(_type, _ext)


@asynccontextmanager
async def lifespan(_app):
    from app.core import store
    from app.services import background

    store.recover_interrupted()  # jobs cut off by the last shutdown
    background.start()  # scheduled posts and channel checks
    key_file = settings.storage_dir / "pexels.key"
    if not settings.pexels_key and key_file.exists():
        settings.pexels_key = key_file.read_text(encoding="utf-8").strip() or None
    yield


def create_app() -> FastAPI:
    from app.core import logs

    logs.setup()
    app = FastAPI(
        lifespan=lifespan,
        title=settings.app_name,
        version=settings.version,
        description="Turn long YouTube videos into vertical Shorts with captions.",
    )
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    app.include_router(health_router)
    app.include_router(jobs_router)
    app.include_router(music_router)
    app.include_router(fonts_router)
    app.include_router(media_router)
    app.include_router(presets_router)
    app.include_router(share_router)
    app.include_router(schedule_router)
    app.include_router(watch_router)
    app.include_router(reddit_router)
    app.include_router(accounts_router)
    app.include_router(youtube_router)
    app.include_router(instagram_router)

    @app.post("/mcp", tags=["mcp"])
    async def mcp_http(request: Request):
        """MCP over HTTP (JSON-RPC). Tools call this same server."""
        from starlette.concurrency import run_in_threadpool

        from app import mcp_server

        msg = await request.json()
        key = request.headers.get("x-api-key") or settings.api_key
        api = mcp_server.Api(str(request.base_url), key)
        reply = await run_in_threadpool(mcp_server.handle, msg, api)
        return JSONResponse(reply) if reply is not None else Response(status_code=202)

    @app.middleware("http")
    async def access_guard(request: Request, call_next):
        from app.services import access

        host = request.client.host if request.client else None
        if not access.allowed(request.url.path, host, request.headers):
            if access.users():
                return Response("Sign in to ReelCut", status_code=401,
                                headers={"WWW-Authenticate": 'Basic realm="ReelCut"'})
            return JSONResponse({"detail": "Missing or wrong API key"}, status_code=401)
        return await call_next(request)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


app = create_app()
