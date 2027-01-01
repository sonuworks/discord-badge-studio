<div align="center">

# Troubleshooting & Error Codes

**Quick diagnosis for HTTP codes, Gateway codes, token revocations, and badge counting issues**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="architecture.md"><img src="https://img.shields.io/badge/Prev-Architecture-8b5cf6?style=flat-square" alt="Prev: Architecture" /></a>
  <a href="faq-and-safety.md"><img src="https://img.shields.io/badge/Next-FAQ%20%26%20Safety-ef4444?style=flat-square" alt="Next: FAQ & Safety" /></a>
</p>

</div>

---

## Error Code Quick Reference

| Code | Where You See It | Meaning | What To Do |
| :---: | :--- | :--- | :--- |
| **`HTTP 401`** | REST API, Profile, Badge Studio, Data & Privacy (`TOKEN INVALID (401)`) | Token is missing, incomplete, expired, or revoked by Discord | Copy a fresh `authorization` token into **Configuration**, click **Validate** and **Save**. |
| **`HTTP 403`** | `/api/v9/science` or REST | Cloudflare or permission block | Copy `cf_clearance` from DevTools -> Application -> Cookies -> `https://discord.com` and save it with your cookie header. |
| **`HTTP 405`** | HypeSquad **Join / Switch** (`POST /api/v9/hypesquad/online`) | Discord has disabled joining/switching houses server-side | Not an app bug. Discord rejects `POST` and `PUT` at the edge with `405 Method Not Allowed`. `DELETE` (**Leave House**) still routes normally. |
| **`HTTP 429`** | Any REST endpoint | Rate limited by Discord | Wait for the built-in **Rate Guard** cooldown pill on the Dashboard to clear automatically. |
| **`4003`** | Browser DevTools console | Gateway WebSocket lost authentication | Typically precedes `INVALID_SESSION` and `4004` when Discord revokes a session token. |
| **`4004`** | Gateway / `stream.py` | Fatal authentication failure (invalid or revoked token) | Stop reconnecting, check if your browser also logged out, and see [Browser Logs Out Immediately](#browser-logs-out--token-invalidated-4003--4004--401). |

---

## Common Issues & Fixes

### Browser Logs Out / Token Invalidated (`4003 -> 4004 -> 401`)

**Symptoms:**
- As soon as a token is used in a script or tool, Discord logs the browser out (`Please log in again.`).
- DevTools console shows: `4003 (Not authenticated)` -> `[RESUME]` -> `[INVALID_SESSION]` -> `4004 (Authentication failed)` -> `401 (Unauthorized)` on `/users/@me`.

**Why this happens:**
- This is **server-side session revocation** by Discord. Discord progressively rolls out stricter session-integrity checks across account buckets, correlating TLS/HTTP2 fingerprints (`JA3`/`JA4`), `X-Super-Properties`, `X-Installation-Id`, and dual-client activity.
- Even on clean zero-extension browsers or accounts that have never had a token extracted, flagged/bucketed accounts can get revoked immediately across **all** Python/Node tools (including this app and `BadgeMaxxer`).

**What you can do:** (See full dedicated guide: **[Token Invalidation & Browser Logout Issue](token-invalid-issue.md)**)
1. **Use Direct In-App Login (Recommended Fix):** Go to **Configuration -> SIGN IN WITH DISCORD (DEDICATED SESSION)** and sign in with **Email + Password + 2FA**. This mints a separate session token via `/api/v9/auth/login` instead of reusing your browser token, fixing the logout/invalidation loop cleanly.
2. **New login email (non-2FA accounts):** If Discord sends a verification email, click **Verify Login** in your inbox and click **SIGN IN** again.
3. **Use Desktop Stand-Ins for Game Time:** Stand-Ins never touch or send your user token, so Discord Desktop stays logged in normally.
4. **Clear stuck login loops:** If a browser loops on `Please log in again`, open DevTools (`F12`) -> **Application** -> **Storage** -> **Clear site data** for `discord.com`.

---

### Game Time Hours Not Increasing in Daily 24h Endpoint Mode

**Why:** Discord patched bulk `/api/v9/science` Game Time claiming and enforces a hard **24h/day** cap (and may ignore pure endpoint hours on some accounts). **Game Variety** titles still credit normally via `/api/v9/science`.

**Fix:** Switch to **Games Studio -> Desktop Stand-Ins Mode** with the official Discord Desktop app (or supported clients like Vesktop, Equibop, Legcord, ArmCord, WebCord, or Phoenix) open.

---

### Desktop Stand-Ins Not Detected by Discord

**Check each item:**
1. Is **Discord Desktop** (or a supported client with **arRPC / Rich Presence** enabled) actually running?
2. Is **Activity Privacy -> Share your detected activities with others** turned **ON** in Discord settings?
3. On **Linux**:
   - **Snap Discord** requires: `snap connect discord:system-observe`.
   - **Flatpak Discord** cannot see host processes; use a native `.deb`/`.rpm`/`.tar.gz` build.
   - Do not run the script with `sudo` if Discord runs under your normal user account.
4. Keep **10-minute pacing** active between different titles (built in automatically).

---

### Streaming Hours Not Counting

1. **Viewer requirement:** Discord ignores streams with **0 viewers**. Make sure at least **1 friend or your Alt Viewer (`OP 20`)** is in the voice channel watching.
2. **Data & Privacy consent:** Verify both **Use data to improve Discord** (`usage_statistics`) and **Use data to personalize my Discord experience** (`personalization`) are **ON** inside **Configuration**.
3. **Aggregation delay:** Wait **24 to 48 hours** for Discord's backend analytics pipeline to update your badge progress.

---

### `Auto-Fetch Base` Only Gets `__dcfduid` and `__sdcfduid`

**This is expected behavior.** A direct HTTP request to `discord.com/app` only returns Discord's base cookies. `cf_clearance` is only issued after a real browser passes Cloudflare's JS challenge.

- Base cookies alone are enough for `HTTP 204` on most networks.
- Only add `cf_clearance` manually from DevTools if you actually see `HTTP 403`. Once saved, **Auto-Fetch Base** automatically preserves it.

---

### `HypeSquad` Join / Switch Shows `HTTP 405 Method Not Allowed`

Discord disabled `POST` and `PUT` on `/api/v9/hypesquad/online` at the API edge (`405 Method Not Allowed`). This affects all external tools and browser console snippets alike. `DELETE /api/v9/hypesquad/online` (**Leave House**) is still active if you want to remove an existing badge. See full dedicated guide: **[HypeSquad Houses API Issue (`HTTP 405`)](hypesquad-issue.md)**.

---

### `Failed to fetch` on Login or Any Button

This browser error means the app window could **not reach the local Python backend** (`127.0.0.1`). Check these four things in order:

1. **Always launch via `launch_app.bat` or `python main.py`:** Do **not** double-click `app/index.html` directly (`file:///...`). The UI needs the Python server started by `main.py`.
2. **Keep the `main.py` terminal window open:** Closing or crashing the launcher terminal kills the backend server, causing `Failed to fetch` on login and every button. Restart `main.py` (App mode) to reconnect.
3. **Restart after updating files:** If you pulled/replaced files while an older copy of `main.py` was running, close all app/terminal windows and relaunch `main.py` so the updated `/api/*` routes load.
4. **Firewall, antivirus, or VPN/proxy blocking loopback:** Whitelist `python.exe` for local connections (`127.0.0.1`), and temporarily disable strict VPN/proxy rules or browser extensions that block `localhost` / `127.0.0.1`.

> [!TIP]
> If the error still happens on a fresh restart, check the `main.py` terminal window for any Python traceback and share the masked lines in the Support Server.

---

### `April Fools` Badge Name Mismatch

Earlier builds mapped `april_fools_2026` incorrectly. This is already fixed:
- `april_fools_2026` -> **Last Meadow Online** (`assets/last-meadow.png`)
- `april_fools_2024` -> **A Clown, For a Limited Time** (`assets/special/discord-lootbox.svg`)

---

### Still Stuck?

1. Open **Live Console** and click **Export `.log`** (make sure **Mask Tokens in Console** is **ON**).
2. Review the **Ticket Guide & Support Rules** inside the app's **Support & Hosting** tab.
3. Open a ticket in the **[Discord Support Server](https://discord.gg/rRsZZNzaqh)** with the tab name (`Games Studio` / `Streaming Studio` / `Configuration`) and masked log lines.

---

<div align="center">

**Prev:** [Architecture & API](architecture.md) | **Next:** [FAQ, Use Cases & Safety](faq-and-safety.md)

</div>
