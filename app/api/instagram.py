"""Connect an Instagram professional account from the web UI."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.models import InstagramConnect
from app.services import instagram

router = APIRouter(prefix="/instagram", tags=["instagram"])


def _status() -> dict:
    acc = instagram.load_account()
    return {"connected": acc is not None, "username": acc.username if acc else None,
            "mode": acc.mode if acc else None, "accounts": instagram.accounts()}


@router.get("/status")
def status() -> dict:
    return _status()


@router.post("/connect")
def connect(body: InstagramConnect) -> dict:
    try:
        instagram.connect(body.token, body.app_id, body.app_secret, name=body.name)
    except instagram.InstagramError as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # network problems
        raise HTTPException(502, f"Could not reach Instagram: {exc}") from exc
    return _status()


@router.post("/disconnect")
def disconnect(account: str | None = None) -> dict:
    instagram.disconnect(account)
    return _status()
