"""Connect a YouTube channel from the web UI (no command line needed)."""
from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse

from app.services import publisher

router = APIRouter(prefix="/youtube", tags=["youtube"])


@router.get("/status")
def status() -> dict:
    return {"connected": publisher.is_authorized(), "has_client": publisher.has_client(),
            "accounts": publisher.accounts()}


@router.post("/client", status_code=201)
async def upload_client(file: UploadFile = File(...)) -> dict:
    try:
        publisher.save_client(await file.read())
    except publisher.PublishError as exc:
        raise HTTPException(422, str(exc)) from exc
    return status()


def _callback_url(request: Request) -> str:
    # Google only allows plain http for loopback addresses, so always use 127.0.0.1.
    port = request.url.port or 80
    return f"http://127.0.0.1:{port}/youtube/callback"


@router.get("/connect")
def connect(request: Request, account: str | None = None) -> RedirectResponse:
    """Start Google sign-in; ``account`` connects an extra channel under that name."""
    try:
        url = publisher.start_auth(_callback_url(request), account)
    except publisher.PublishError as exc:
        raise HTTPException(409, str(exc)) from exc
    return RedirectResponse(url)


@router.get("/callback")
def callback(state: str = "", code: str = "", error: str = ""):
    if error:
        return HTMLResponse(f"<p>YouTube was not connected ({error}). <a href='/'>Back to ReelCut</a></p>", 400)
    try:
        publisher.finish_auth(state, code)
    except publisher.PublishError as exc:
        return HTMLResponse(f"<p>{exc} <a href='/'>Back to ReelCut</a></p>", 400)
    return RedirectResponse("/?youtube=connected")


@router.post("/disconnect")
def disconnect(account: str | None = None) -> dict:
    publisher.disconnect(account)
    return status()
