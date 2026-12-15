"""ReelCut MCP server: lets Claude, ChatGPT, Cursor or any MCP client make clips, check them and schedule posts.

Two ways in, same tools:
- stdio (Claude Desktop, Cursor):  python -m app.mcp_server   (talks to the ReelCut server at REELCUT_URL)
- HTTP (ChatGPT connectors, remote clients): POST /mcp on the running ReelCut server
No extra packages: plain JSON-RPC 2.0 as the MCP spec describes.
"""
from __future__ import annotations

import json
import os
import sys
from typing import Any

import httpx

PROTOCOL = "2024-11-05"
OPT = {"type": "object", "description": "Optional JobOptions, e.g. {\"clips\": 3, \"aspect\": \"9:16\", \"caption_style\": \"hormozi\", "
       "\"remove_silence\": true, \"clip_prompt\": \"pricing\"}. See /docs for every option."}
TOOLS = [
    {"name": "make_clips", "description": "Start making short clips from a video link (YouTube, Vimeo, Twitch, Loom, direct .mp4 ...).",
     "inputSchema": {"type": "object", "properties": {"url": {"type": "string"}, "options": OPT}, "required": ["url"]}},
    {"name": "job_status", "description": "Progress and finished clips (titles, viral scores, posts, download links) of a job.",
     "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}},
    {"name": "list_jobs", "description": "Recent ReelCut projects.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "find_other_clips", "description": "Pick clips again on the same video with a new prompt (e.g. 'the funny parts').",
     "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}, "prompt": {"type": "string"},
                                                      "clips": {"type": "integer"}}, "required": ["job_id"]}},
    {"name": "render_clips", "description": "Render suggested clips that are waiting for review.",
     "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}},
    {"name": "schedule_post", "description": "Schedule a finished clip to a platform at an ISO time with timezone.",
     "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}, "clip": {"type": "integer"},
                                                      "platform": {"type": "string"}, "when": {"type": "string"},
                                                      "account": {"type": "string"}},
                     "required": ["job_id", "clip", "platform", "when"]}},
    {"name": "list_scheduled", "description": "Scheduled, posted and failed posts.", "inputSchema": {"type": "object", "properties": {}}},
]


class Api:
    def __init__(self, base: str | None = None, key: str | None = None, client=None):
        self.base = (base or os.environ.get("REELCUT_URL", "http://127.0.0.1:8000")).rstrip("/")
        headers = {"X-API-Key": key or os.environ.get("REELCUT_API_KEY", "")} if (key or os.environ.get("REELCUT_API_KEY")) else {}
        self.http = client or httpx.Client(base_url=self.base, headers=headers, timeout=60)

    def call(self, method: str, path: str, body=None):
        res = self.http.request(method, path, json=body)
        data = res.json() if res.content else None
        if res.status_code >= 400:
            raise RuntimeError((data or {}).get("detail", f"HTTP {res.status_code}") if isinstance(data, dict) else res.text)
        return data


def _brief(job: dict, base: str) -> dict:
    return {"id": job["id"], "status": job["status"], "progress": job["progress"], "title": job.get("title"),
            "error": job.get("error"),
            "clips": [{"n": c["index"], "title": c.get("title"), "start": c["start"], "end": c["end"],
                       "viral": c.get("viral"), "video": base + c["video_url"] if c.get("video_url") else None,
                       "posts": c.get("posts")} for c in job.get("clips", [])]}


def run_tool(api: Api, name: str, args: dict):
    if name == "make_clips":
        return _brief(api.call("POST", "/jobs", {"url": args["url"], **(args.get("options") or {})}), api.base)
    if name == "job_status":
        return _brief(api.call("GET", f"/jobs/{args['job_id']}"), api.base)
    if name == "list_jobs":
        return [{"id": j["id"], "title": j.get("title"), "status": j["status"], "clips": len(j.get("clips", []))}
                for j in api.call("GET", "/jobs?limit=20")]
    if name == "find_other_clips":
        body = {"clip_prompt": args.get("prompt") or ""} | ({"clips": args["clips"]} if args.get("clips") else {})
        return _brief(api.call("POST", f"/jobs/{args['job_id']}/reselect", body), api.base)
    if name == "render_clips":
        return _brief(api.call("POST", f"/jobs/{args['job_id']}/render", {}), api.base)
    if name == "schedule_post":
        return api.call("POST", "/schedule", {"job_id": args["job_id"], "n": args["clip"], "platform": args["platform"],
                                              "when": args["when"], "account": args.get("account")})
    if name == "list_scheduled":
        return api.call("GET", "/schedule")
    raise KeyError(name)


def handle(msg: dict, api: Api) -> dict | None:
    result: dict[str, Any]
    """One JSON-RPC message in, one response out (None for notifications)."""
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "reelcut", "version": "1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            out = run_tool(api, str(params.get("name")), params.get("arguments") or {})
            result = {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}]}
        except KeyError:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32602, "message": f"Unknown tool {params.get('name')}"}}
        except Exception as exc:  # noqa: BLE001 - tool errors go back to the model
            result = {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    api = Api()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            reply = handle(json.loads(line), api)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
