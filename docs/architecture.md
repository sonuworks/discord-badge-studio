<div align="center">

# Architecture & API Reference

**System design, protocol flows, rate limiting, and local HTTP/SSE endpoints**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="terminal-mode.md"><img src="https://img.shields.io/badge/Prev-Terminal%20Mode-0ea5e9?style=flat-square" alt="Prev: Terminal Mode" /></a>
  <a href="troubleshooting.md"><img src="https://img.shields.io/badge/Next-Troubleshooting-f59e0b?style=flat-square" alt="Next: Troubleshooting" /></a>
</p>

</div>

---

## High-Level System Architecture

```mermaid
flowchart TD
    Launcher["main.py / launch_app.bat"] -->|"Choice 1 (Default)"| Server["backend/server.py<br/>Threaded HTTP + SSE Server"]
    Launcher -->|"Choice 2"| CLI["Standalone CLI<br/>backend/games.py & stream.py"]
    Server <--> UI["app/ (HTML/CSS/JS)<br/>Edge/Chrome App Window"]
    Server --> Engines["backend/engines.py<br/>Controllers & EventBus"]
    Engines --> Games["backend/games.py"]
    Engines --> Stream["backend/stream.py"]
    Engines --> Profile["backend/profile.py"]
    Engines --> Catalog["backend/badge_catalog.py<br/>+ backend/badge_assets.py"]
    Games --> RL["backend/rate_limiter.py<br/>Per-Token Bucket Guard"]
    Stream --> RL
    Profile --> RL
    Engines --> RL
    RL --> Discord[("Discord API &<br/>Gateway / SFU")]
    Games <--> State[("session.json<br/>gametime_progress.json<br/>stream_state.json")]
    Stream <--> State
    Engines <--> State
```

---

## Streaming Protocol Sequence (Voice v8 + DAVE MLS + Alt Watcher)

```mermaid
sequenceDiagram
    participant App as stream.py Engine
    participant GW as Main Gateway (v9)
    participant VWS as Voice WS (v8)
    participant SWS as Stream RTC WS (v8)
    participant Alt as Alt Watcher (OP 20)
    participant Sci as /api/v9/science

    App->>GW: OP 41 (Client Init) + OP 2 (IDENTIFY)
    App->>GW: OP 4 (Join Voice Channel, flags: 2)
    GW-->>App: VOICE_STATE_UPDATE + VOICE_SERVER_UPDATE
    App->>VWS: Connect /?v=8 + UDP Discovery + Keepalive
    VWS-->>App: DAVE MLS Negotiation Ready
    App->>GW: OP 18 (STREAM_CREATE)
    GW-->>App: STREAM_CREATE + STREAM_SERVER_UPDATE
    App->>SWS: Connect Stream RTC v8 + H.264/Opus + RTCP
    App->>Sci: video_stream_started + secure_frames_transition
    Alt->>GW: OP 2 (IDENTIFY) + OP 4 (Join Same VC)
    Alt->>GW: OP 20 (STREAM_WATCH)
    Alt->>SWS: Connect Receiver v8 + DAVE MLS (rx active)
    Note over App,Sci: Auto-flush cycle every 10 hours (video_stream_ended)
```

---

## Directory & Module Breakdown

| Path | Responsibility |
| :--- | :--- |
| `main.py` | Interactive mode menu (`[1] App` default, `[2] Terminal`), spawns local server and Edge/Chrome app window |
| `launch_app.bat` | Windows bootstrapper: checks Python, installs missing packages, runs `main.py` |
| `app/index.html` | Single-page desktop layout for all 9 views |
| `app/styles.css` | Dark emerald theme, glassmorphic Badge Studio, responsive grids, hidden scrollbars |
| `app/app.js` | Frontend state, SSE client, API calls, charts, Badge Studio filters, credential sync |
| `backend/server.py` | Threaded HTTP/SSE server serving `/app/*`, `/assets/*`, and `/api/*` |
| `backend/engines.py` | Thread-safe controllers (`CredentialsStore`, `GamesController`, `StreamController`, `ProfileController`, `BadgeStudioController`, `HypeSquadController`) + `EventBus` |
| `backend/games.py` | Detectable game catalog, Daily 24h Endpoint, Desktop Stand-Ins, Game Variety, PE32+ Fingerprint, OS scheduler |
| `backend/stream.py` | Pure-stdlib WebSocket client, Voice v8, Stream RTC v8, UDP transport, DAVE MLS (`dave.py`), Alt Watcher, Go Live `/science` |
| `backend/profile.py` | Profile & `/users/@me/badges` fetcher, tier calculation, icon mapping (including April Fools 2024 vs 2026) |
| `backend/badge_catalog.py` | Complete badge catalog (tiers, rarity %, claim status, claim steps, server badges, flairs, archive) |
| `backend/badge_assets.py` | Tier icon definitions for Game Time, Game Variety, and Streaming |
| `backend/rate_limiter.py` | Centralized per-token sliding-window + Discord bucket (`X-RateLimit-*`) + `429` retry guard |
| `backend/error_handler.py` | Global exception hook and benign disconnect filtering |

---

## Header & Session Consistency

All REST controllers in `backend/engines.py` share a single session object (`_shared_session()`):
- `_shared_super_props()` builds one consistent UUIDv4-backed `x-super-properties` payload per app run.
- `_shared_user_agent()` returns the exact `browser_user_agent` inside those properties.
- `_ua_from_super_props()` in both `backend/games.py` and `backend/stream.py` ensures every outgoing HTTP request matches the exact Discord client version declared in its `x-super-properties` header.

---

## Local HTTP & SSE API Reference

### `GET` Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `/api/events` | Server-Sent Events (SSE) stream for `init`, `log`, `games_status`, `stream_status`, `state_changed`, `logs_cleared` |
| `/api/overview` | Combined auth summary, Games/Stream snapshots, preferences, and recent logs (`?force=1` forces live badge fetch) |
| `/api/games/catalog` | Searchable detectable games catalog (`?q=...&limit=60`) |
| `/api/games/schedule` | Daily OS scheduler status and today's progress |
| `/api/stream/guilds` | Fetches joined Discord servers (`?force=1` bypasses 12s cache) |
| `/api/stream/channels` | Lists voice/stage channels for `?guild_id=...` |
| `/api/stream/explorer/refresh` | Refreshes guild/channel explorer state |
| `/api/profile` | Inspects profile & badges for `?user_id=...` (blank = self) |
| `/api/badge-studio` | Full badge catalog, reference sections, and synced live unlock status |
| `/api/hypesquad/status` | Active HypeSquad House and synced user summary |
| `/captcha-widget` | Serves the visible dark-mode hCaptcha popup page so the user can complete verification directly |
| `/api/settings` | Reads `session.json` and `gui_prefs.json` |
| `/api/settings/discord-consent` | Live `usage_statistics` and `personalization` flags from `/users/@me/consent` |
| `/api/rate-limit` | Current `RATE_LIMITER` bucket and cooldown snapshot |
| `/api/health/errors` | Recent captured backend exceptions + rate-limit snapshot |

### `POST` Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `/api/games/daily/start` | Starts Daily 24h Endpoint batch (`hours_per_title` default `0.5`, `title_count`) |
| `/api/games/variety/start` | Starts Game Variety batch (`count`, `hours_per_game` default `1.0`, `shuffle`) |
| `/api/games/standins/start` | Starts Desktop Stand-Ins (`title_ids`, `hours`) |
| `/api/games/stop` | Stops active Games task |
| `/api/games/schedule/install` | Installs daily OS task at `time` (`HH:MM`) |
| `/api/games/schedule/remove` | Removes daily OS task |
| `/api/games/fingerprint` | Generates/saves PE32+ executable fingerprint |
| `/api/stream/start` | Starts Go Live Voice v8 + Alt Watcher (`guild_id`, `channel_id`, `guild_name`) |
| `/api/stream/stop` | Cleanly ends stream and flushes `video_stream_ended` |
| `/api/stream/rejoin` | Forces voice channel rejoin |
| `/api/stream/consent/check` | Checks consent toggles and live streaming badge baseline |
| `/api/stream/consent/grant` | Enables both required `/users/@me/consent` flags |
| `/api/hypesquad/join` | Attempts `POST /api/v9/hypesquad/online` (currently returns `HTTP 405` from Discord) |
| `/api/hypesquad/leave` | Calls `DELETE /api/v9/hypesquad/online` to remove current house |
| `/api/settings/session/save` | Saves field(s) to `session.json` |
| `/api/settings/session/reset` | Resets one field in `session.json` |
| `/api/settings/session/reset-all` | Stops pipelines and wipes `session.json` (requires `confirm: true`) |
| `/api/settings/prefs/save` | Updates `gui_prefs.json` |
| `/api/settings/validate-token` | Validates Main or Alt token against `/users/@me` |
| `/api/settings/refresh-analytics` | Refreshes `analytics_token` from `/users/@me?with_analytics_token=true` |
| `/api/settings/fetch-cookies` | Refreshes base cookies while preserving `cf_clearance` |
| `/api/settings/discord-login` | Mints a dedicated session token via `POST /api/v9/auth/login` (supports `captcha_key` + `captcha_rqtoken` and `x-fingerprint`) |
| `/api/settings/discord-login/mfa` | Completes `POST /api/v9/auth/mfa/totp` with a 6-digit authenticator code |
| `/api/settings/discord-consent` | Updates `usage_statistics` and/or `personalization` on Discord |
| `/api/logs/clear` | Clears in-memory log buffer |

---

<div align="center">

**Prev:** [Terminal Mode Guide](terminal-mode.md) | **Next:** [Troubleshooting](troubleshooting.md)

</div>
