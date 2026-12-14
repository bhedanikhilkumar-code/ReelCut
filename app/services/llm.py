"""Tiny client for any OpenAI-compatible chat completions API."""
from __future__ import annotations

import json
import re

import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    pass


def is_enabled() -> bool:
    return bool(settings.llm_base_url)


def chat_json(system: str, user: str) -> dict | list:
    """Send a chat request and parse the first JSON object/array in the reply."""
    if not is_enabled():
        raise LLMError("LLM is not configured (set REELCUT_LLM_BASE_URL)")
    headers = {"Content-Type": "application/json"}
    if settings.llm_api_key:
        headers["Authorization"] = f"Bearer {settings.llm_api_key}"
    payload = {
        "model": settings.llm_model,
        "temperature": 0.3,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    url = (settings.llm_base_url or "").rstrip("/") + "/chat/completions"
    try:
        res = httpx.post(url, json=payload, headers=headers, timeout=settings.llm_timeout)
        res.raise_for_status()
        content = res.json()["choices"][0]["message"]["content"]
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LLMError(f"LLM request failed: {exc}") from exc
    return parse_json(content)


def parse_json(text: str) -> dict | list:
    """Pull JSON out of a reply, tolerating ```json fences and chatter."""
    text = re.sub(r"```(?:json)?", "", text)
    match = re.search(r"(\{.*\}|\[.*\])", text, re.S)
    if not match:
        raise LLMError("No JSON in LLM reply")
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        raise LLMError(f"Bad JSON from LLM: {exc}") from exc
