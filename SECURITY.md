# Security policy

## Supported versions

Only the latest release gets security fixes. Please update to the newest version from the
[Releases page](https://github.com/bhedanikhilkumar-code/ReelCut/releases) before reporting.

| Version | Supported |
| ------- | --------- |
| 0.7.x   | yes       |
| < 0.7   | no        |

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability** (private vulnerability reporting). Include:

- what the problem is and what an attacker could do with it,
- steps or a small script to reproduce it,
- the ReelCut version and how you run it (Windows installer, `start.sh`, Docker).

You should get a first reply within 7 days. Once a fix is released you will be credited in the
changelog unless you prefer not to be.

## How ReelCut is meant to run (threat model)

ReelCut is a **local, single-user app**. It listens on your own computer and keeps everything
(videos, transcripts, connected-account tokens) in its `storage` folder.

- **Requests from this computer are trusted.** Requests from `127.0.0.1` / `::1` never need a key.
- **Other devices** must send `REELCUT_API_KEY` (`X-API-Key` or `Authorization: Bearer`) or sign
  in with one of the `REELCUT_USERS` passwords. Without either setting, do not expose the port to
  a network you do not trust.
- **Reverse proxies:** behind a proxy on the same machine every request looks local. Set
  `REELCUT_API_KEY` / `REELCUT_USERS` and require auth at the proxy too.
- **Share links** (`/share/...`) and `/health` are open by design so shared clips play anywhere.
- **Video links** are fetched by yt-dlp on your computer. Only `http(s)` links are accepted, but a
  link can point at any address your computer can reach, so do not let untrusted people submit jobs.
- **No CORS headers** are sent, so other websites cannot call the API from a browser.
- **Secrets** (API keys, social tokens) are stored in `storage/`, never returned by the API, and
  scrubbed from error messages and logs.
- **FFmpeg / yt-dlp** are always started with argument lists, never through a shell.
