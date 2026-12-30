<div align="center">

# FAQ, Use Cases & Safety

**Common questions, practical workflows, security hygiene, and risk analysis**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="troubleshooting.md"><img src="https://img.shields.io/badge/Prev-Troubleshooting-f59e0b?style=flat-square" alt="Prev: Troubleshooting" /></a>
  <a href="../README.md"><img src="https://img.shields.io/badge/Back%20to-README-1f2937?style=flat-square" alt="Back to README" /></a>
</p>

</div>

---

## Common Use Cases

| Use Case | Recommended Workflow |
| :--- | :--- |
| **Explore & track all Discord badges** | Open **Badge Studio** to browse tiers, rarity estimates, claim guides, and live synced unlock counts. |
| **Unlock Game Variety (Tier 10 / 100+ games)** | Use **Games Studio -> Game Variety Booster** (default `1h` per game) with a freshly generated executable fingerprint. |
| **Farm Game Time safely (no token sent)** | Use **Games Studio -> Desktop Stand-Ins Mode** with Discord Desktop open (`10m` pacing). |
| **Automate daily Game Time checks** | Install the OS schedule (`Windows Task Scheduler` / `Linux cron`) via **Games Studio** or `python -m backend.games --install --at 09:00`. |
| **Farm Streaming badge hours (0% GPU)** | Use **Streaming Studio** in a private server with an **Alt Viewer (`OP 20`)** configured so hours count automatically. |
| **Stream local videos to friends** | Replace `assets/video.mp4` with your own clip (requires `ffmpeg` on `PATH`) and start Streaming Studio. |
| **Inspect any Discord user's badge progress** | Open **Profile**, enter any User ID (or leave blank for yourself), and click **Inspect Profile**. |
| **Run headless on a VPS / Linux box** | Run `python main.py` -> `[2] Terminal` (or invoke `python -m backend.stream` / `python -m backend.games` directly). |

---

## Frequently Asked Questions (FAQ)

### General

**Does `launch_app.bat` start the backend automatically?**
Yes. It checks Python dependencies, runs `main.py`, starts the local HTTP/SSE backend thread, and opens the Desktop App window automatically. Closing the window shuts everything down cleanly.

**Are `session.json`, `gametime_progress.json`, `stream_state.json`, `gui_prefs.json`, and `.studio_browser_profile/` created automatically?**
Yes. All five are generated automatically the first time you run or save settings in the app or CLI scripts. Never publish them in a public repo or zip.

**Do Terminal Mode scripts share the same backend and state as the Desktop App?**
Yes. Both share `session.json`, `gametime_progress.json`, `stream_state.json`, and `RATE_LIMITER`. The Desktop App adds the visual UI, **Badge Studio**, **HypeSquad**, **Live Console** SSE, and automatic `/users/@me/consent` enabling before jobs.

**How long does it take for Discord to update my badge progress?**
Typically **24 to 48 hours** during Discord's scheduled analytics aggregation cycles.

---

### Credentials & Technical

**Can this tool work with Discord OAuth2 (`Bearer` tokens) instead of a user token?**
No. Official OAuth2 scopes only allow basic read-only identity/guild lookups. Gateway streaming, `/api/v9/science`, `/users/@me/badges`, `/users/@me/consent`, `/hypesquad/online`, and full `/users/{id}/profile` mutuals all require a first-party user session token.

**Can the tool automatically extract my token from Chrome, Edge, or Discord Desktop?**
No, and intentionally so. Reading protected browser/OS credential storage (LevelDB, DPAPI cookies) matches token-grabber behavior and triggers antivirus detections. Paste your token explicitly inside **Configuration**.

**Do I need to copy `X-Super-Properties` from DevTools into the tool?**
No. The app fetches current client properties from `cordapi.dolfi.es` (with a built-in fallback) and automatically pairs `x-super-properties` with the exact matching `User-Agent` header via `_ua_from_super_props()`.

**Is `cf_clearance` mandatory for Game Variety and Daily 24h runs?**
No. Base cookies (`__dcfduid` + `__sdcfduid`) are enough for most networks. You only need to paste `cf_clearance` if Discord/Cloudflare returns `HTTP 403`.

**Should I generate an Executable Fingerprint before claiming games?**
Yes, it is recommended. It attaches a realistic Windows PE32+ executable signature bound to your account ID to every `launch_game` event. When you switch accounts, the app automatically clears the old fingerprint so you can generate a new one.

**Why does HypeSquad only count as 1 claimable badge instead of 3?**
Discord only lets an account belong to **one** HypeSquad House (Bravery, Brilliance, or Balance) at a time. Badge Studio models them as one mutually exclusive claimable slot.

**Why are the two Data & Privacy toggles required?**
Discord's `/api/v9/science` pipeline only records badge progression when both **Use data to improve Discord** (`usage_statistics`) and **Use data to personalize my Discord experience** (`personalization`) are **ON**. The two Sponsored Content toggles below them are optional.

---

## Trust & Account Risk Disclosure

> [!CAUTION]
> Automating user accounts, sending synthetic telemetry, or running headless streaming clients violates Discord's [Terms of Service](https://discord.com/terms) and [Community Guidelines](https://discord.com/guidelines). You risk account warnings, session revocations (`401` / `4004`), or suspensions. Always test on secondary accounts first.

| Tool | Core Mechanism | Primary Detection Vector | Risk Level | Risk Score |
| :--- | :--- | :--- | :---: | :---: |
| **`stream.py`** (Stream Maximizer) | Real-Time Voice Gateway & UDP Media Stream | Unnatural 24/7 uptime without breaks | **Low Risk** | <img src="../assets/risk_stream.svg" alt="20% Low Risk" height="24" /> |
| **`games.py`** (Game Maximizer) | Synthetic `/api/v9/science` Telemetry | Statistical anomaly audits | **Moderate Risk** | <img src="../assets/risk_games.svg" alt="62% Moderate Risk" height="24" /> |

### Stream Maximizer Risk Profile
<p>
  <img src="../assets/risk_stream.svg" alt="Stream Risk Score: 20% (Low Risk)" width="440" />
</p>

### Game Maximizer Risk Profile
<p>
  <img src="../assets/risk_games.svg" alt="Games Risk Score: 62% (Moderate Risk)" width="440" />
</p>

---

## Security & Publishing Checklist (Fork)

Before sharing logs, screenshots, or publishing your copy of the repository:

- [ ] **Never commit or share:** `session.json`, `.env`, `.studio_browser_profile/`, `stream_state.json`, `gametime_progress.json`, `gui_prefs.json`
- [ ] **Remove generated/unused files:** `__pycache__/`, `backend/__pycache__/`
- [ ] **Keep source folders intact:** `main.py`, `launch_app.bat`, `requirements.txt`, `README.md`, `LICENSE`, `app/`, `backend/`, `assets/`, `docs/`
- [ ] **Keep `Mask Tokens in Console` enabled** whenever recording videos, taking screenshots, or exporting `.log` files.

---

<div align="center">

[![Discord Support](https://img.shields.io/badge/Discord-Join%20Support%20Server-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/JaBugGHQ4m)

Released under the [MIT License](../LICENSE).

</div>
