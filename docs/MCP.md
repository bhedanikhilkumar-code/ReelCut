# Use ReelCut from Claude, ChatGPT or Cursor (MCP)

ReelCut ships an MCP server with these tools: `make_clips`, `job_status`, `list_jobs`, `find_other_clips`,
`render_clips`, `schedule_post`, `list_scheduled`. Start ReelCut first (it must be running).

## Claude Desktop / Cursor (stdio)
Add to `claude_desktop_config.json` (Claude) or `.cursor/mcp.json` (Cursor):
```json
{
  "mcpServers": {
    "reelcut": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "C:/path/to/ReelCut",
      "env": { "REELCUT_URL": "http://127.0.0.1:8000" }
    }
  }
}
```
Then ask: "Make 3 Hinglish shorts from <link> with silences removed and schedule the best one on YouTube tomorrow 6 pm IST."

## ChatGPT and other remote clients (HTTP)
ReelCut answers MCP JSON-RPC at `POST /mcp`. Remote apps need a public HTTPS address (for example a tunnel) and,
because they are not on this computer, `REELCUT_API_KEY` set and sent as the `X-API-Key` header.
