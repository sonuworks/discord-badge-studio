<div align="center">

# Desktop App Guide

**Complete walkthrough of every sidebar section, feature, and control**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="getting-started.md"><img src="https://img.shields.io/badge/Prev-Getting%20Started-374151?style=flat-square" alt="Prev: Getting Started" /></a>
  <a href="terminal-mode.md"><img src="https://img.shields.io/badge/Next-Terminal%20Mode-0ea5e9?style=flat-square" alt="Next: Terminal Mode" /></a>
</p>

</div>

---

## Sidebar Navigation Map

```text
WORKSPACE
  └── Dashboard           Live overview, dual donuts, activity pulse

MAXIMIZER
  ├── Streaming Studio    Go Live Voice v8, DAVE E2EE, Alt Watcher, Explorer
  ├── Games Studio        Daily 24h Endpoint, Stand-Ins, Variety & Fingerprint
  ├── Live Console        Real-time SSE telemetry logs & export
  └── Configuration       Preferences, Data & Privacy toggles, session.json

PROFILE & BADGES
  ├── Profile             Live Profile & Badge Progression Inspector
  ├── Badge Studio        Complete badge library, tiers, rarity & claim guides
  └── HypeSquad           House of Bravery, Brilliance & Balance selector

SUPPORT
  └── Support & Hosting   24/7 cloud hosting overview, ticket rules & links
```

> [!TIP]
> Use the **Quick filter...** input at the top of the sidebar to jump to any section by keyword. The bottom footer shows live pipeline state (`READY`, `RUNNING`, `SETUP`, or `401`) and includes a quick **RESET SESSION** shortcut.

---

## 1. Dashboard (`WORKSPACE`)

![Discord Badge Studio Dashboard](https://media.discordapp.net/attachments/1403540020736032790/1587866990930821312/image.png?ex=6b367fdf&is=6b352e5f&hm=3eb5b61df5bac20a593f5aa86c48f0d9f953be2ca5976d9870286682ecf8a92a&format=webp&quality=lossless&width=1536&height=823)

The Dashboard gives you a live snapshot of both Discord's official account data and your local app activity.

| Component | What It Displays |
| :--- | :--- |
| **Top Action Buttons** | **Show My Profile**, **Daily 24H Games**, and **Open Stream Studio** for one-click navigation |
| **4 KPI Cards** | **Game Variety**, **Game Time**, **Streaming Hours**, and **Auth & Engine Readiness** (ring showing readiness across token, cookie, analytics token, and alt viewer token) |
| **Badge Progression Breakdown** | Dual donut card separated by a horizontal divider:<br>- **Top half (`LIVE PROFILE`):** Real-time values pulled from Discord API (`/users/@me/badges`).<br>- **Bottom half (`CLAIMED IN THIS APP`):** Local counters from `session.json` and remaining daily games budget. |
| **Active Workers & Daily Budget** | Live count of running pipelines (Games, Stream, Alt Watcher) and % of today's 24h budget used |
| **Live Telemetry Activity Pulse** | Real-time sparkline with status pills for **Rate Guard**, **Science**, and **Stream v8** |
| **Mini Console & Badge Stack** | Recent log lines with copy/clear controls and an at-a-glance stack of active badge tracks |

---

## 2. Streaming Studio (`MAXIMIZER`)

![Discord Badge Studio Streaming Studio](https://media.discordapp.net/attachments/1403540020736032790/1587868306797236386/image.png?ex=6b368119&is=6b352f99&hm=121f9c9a10a0f0a03115062c3f87d71394e3e1534776008880a421527672bd87&format=webp&quality=lossless&width=1536&height=820)

Streaming Studio runs a headless Go Live broadcast pipeline over **Voice WebSocket v8**, **Stream RTC v8**, and **DAVE MLS E2EE** with zero GPU usage.

### Key Panels

1. **Live Voice v8 + DAVE E2EE + Alt Watcher Signal Path**
   A 5-node pipeline bar that lights up sequentially as each stage comes online (long endpoints truncate cleanly with hover tooltips):
   - **Gateway v9** (`op 41` + `op 2` user identification)
   - **Voice WS v8** (`op 4 flags: 2` + UDP discovery)
   - **Stream RTC v8** (DAVE MLS + H.264/Opus media session)
   - **SFU & `/science`** (`HTTP 204 Accepted` Go Live telemetry)
   - **Alt Watcher Rx** (secondary account watching via `OP 20`, or standby if no alt token is set)

2. **Discord Server & Voice Channel Explorer**
   - Filterable server list with live icons.
   - Voice and stage channel list with bitrates and active indicator.
   - Clicking a channel automatically remembers your default server/channel IDs in `session.json`.

3. **Live Counters & Privacy Consent**
   - **Counters:** `Counted Hours`, `Wall Elapsed`, `Active Viewers`, and `SFU Pixel Demand`.
   - **Technical Telemetry:** Stream Key, Region/RTC channel ID, Voice MSID, Stream MSID, DAVE MLS state, Science status, and `@me/badges` baseline.
   - **Cycle Cap:** Tracks the `10:00:00` auto-flush cycle timer automatically.
   - **Controls:** Start Stream, Stop Stream (cleanly flushes `video_stream_ended`), Force Rejoin, and Consent Check/Grant.

> [!IMPORTANT]
> Streaming hours **only** count when at least **1 viewer** is in the voice channel and both Data & Privacy toggles are **ON**. Configure an Alt Viewer token in Configuration to automate the viewer requirement with `OP 20`.

---

## 3. Games Studio (`MAXIMIZER`)

At the top, two tier tracks show all 10 milestones for **Game Time** (`Casual` -> `Eternal`, 5,000h) and **Game Variety** (`Sampler` -> `Universalist`, 100 titles). Below are three tabbed modes:

### Tab A: Daily 24h Endpoint Mode
- Dispatches **`0.5h`** (`30 min`) per detectable title across up to **`48` titles/day** (`24.00h/day`).
- Live progress bar showing today's claimed titles and hours.
- **Automated Daily OS Schedule:** Pick a daily trigger time (`HH:MM` 24-hour format) to install or remove a Windows Task Scheduler job or Linux cron job that runs `python -m backend.games --run` automatically.

> [!NOTE]
> Discord enforces a strict **24h/day server-side cap** on Game Time telemetry via `/api/v9/science` and may ignore pure endpoint Game Time hours on some accounts. For guaranteed Game Time progression, use **Desktop Stand-Ins Mode**.

### Tab B: Desktop Stand-Ins Mode (Recommended for Game Time)
- Search Discord's detectable games catalog and select one or more titles.
- Runs harmless dummy executables one by one with **10-minute start pacing** (`MIN_STANDIN_MINUTES = 10`).
- Launches both the main `binary_name` (visible window) and the folder variant (hidden window) so the desktop client detects it reliably.
- Supports official **Discord Desktop**, plus **Discord Phoenix**, **Vesktop**, **Equibop**, **Legcord**, **ArmCord**, and **WebCord** (requires Rich Presence / `arRPC` enabled on alternative clients).
- Does **not** send your user token anywhere, making it completely immune to token-invalidation errors.

### Tab C: Game Variety Booster & Fingerprint
- **Game Variety Claimer:** Pick how many unique games to claim and hours simulated per game (defaults to **`1` hour**). Optional shuffle toggle randomizes unclaimed titles.
- **Completion Feedback:** When a Variety or Daily batch finishes, a **COMPLETED** banner (`100%`) and a `4.5s` success popup remain on screen showing how many titles were claimed.
- **Executable Fingerprint:** Generates and saves a deterministic 32-char BLAKE2s signature derived from a Windows PE32+ executable and your account ID.

---

## 4. Live Console (`MAXIMIZER`)

Real-time Server-Sent Events (SSE) log stream covering every backend subsystem:
- Categories: `games`, `stream`, `voice`, `dave`, `viewer`, `science`, `ratelimit`, `settings`, `profile`, `system`.
- Actions: Category filter pills, live text search, **Copy**, **Export `.log`**, and **Clear**.
- Token masking automatically redacts your main token, alt token, analytics token, and cookies when enabled.

---

## 5. Configuration (`MAXIMIZER`)

| Section | Features |
| :--- | :--- |
| **Preferences** | **Mask Tokens in Console** (recommended ON) and **Auto-Fetch Base Cookies** (with `?` info popovers) |
| **Discord Settings (Data & Privacy)** | Live account toggles synced to `/users/@me/consent` for **Use data to improve Discord** and **Use data to personalize my Discord experience**. Status pill displays `BOTH ON · READY`, `ACTION NEEDED`, `NO TOKEN`, or `TOKEN INVALID (401)`. |
| **Sign In with Discord (Recommended)** | **Dedicated Session Login** via `/api/v9/auth/login`: choose **Main Discord Token** or **Alt Viewer Token**, enter **Email + Password** (never stored), with visible popup **hCaptcha** and inline **6-digit 2FA / TOTP** support. Mints a separate token so your browser never gets logged out. |
| **Session Credentials (`session.json`)** | Show/Hide toggles, per-field **Save** and **Reset**, **Validate** (Main Token), **Auto-Fetch Base** (Cookie), **Validate Alt** (Alt Token), **Refresh Live** (Analytics Token), Fingerprint Hash, Default Server ID, Default Voice Channel ID. |
| **Danger Zone** | **Reset All Values** stops active pipelines and wipes `session.json` cleanly after typing `RESET` in the confirmation modal. |

> [!TIP]
> Changing or resetting your Main Discord Token automatically clears stale account-specific fields (`analytics_token`, `fetched_at`, `fingerprint`, `last_guild_id`, and `last_channel_id`) so the new account never inherits data from the previous one.

---

## 6. Profile (`PROFILE & BADGES`)

Live Profile Inspector powered by `backend/profile.py` and local `assets/` icons:
- Leave the input blank and click **Show My Profile**, or paste any Discord User ID to inspect another user.
- Displays banner, avatar, display name, username, snowflake ID, legacy tag, mutual friends/servers, and every equipped profile badge (including accurate mapping for `april_fools_2026` as **Last Meadow Online** and `april_fools_2024` as **A Clown, For a Limited Time**).
- Shows live progression bars for **Account Longevity**, **Nitro**, **Server Booster**, **Game Variety**, **Game Time**, and **Streaming**.

---

## 7. Badge Studio (`PROFILE & BADGES`)

A full interactive Discord badge encyclopedia:
- **Animated Loading Splash:** On first open (while unloaded), blurs only the Badge Studio viewport and shows an animated emerald library/badge emblem while syncing the catalog.
- **Account Sync Hero Banner:** Shows how many user badges you have availed, how many tiers you have unlocked, and how many claimable badges remain, with three glowing metric pedestals.
- **Pinned Category Rail:** Unscrollable left sidebar covering **All Badges**, **Progression & Tiers**, **General & Quests**, **Staff & QA**, **Legacy & Events**, **App & Bot**, and **Server, Flairs & Fame**.
- **Status Filters:** `All Status`, `Still Claimable`, `App Automated`, `Availed`, `Locked`, and `Legacy`, plus a **Live Sync** button.
- **Search, Sort & View Toggle:** Search by badge name, tier, rarity, or claim step; sort by Recommended, Availed First, Most Tiers, or Name; toggle between **List View** and **Grid View**.
- **Sticky Detail Inspector:** Displays estimated rarity %, classification, live progress bar, complete tier roadmap, and collapsible step-by-step claim guide.
- **Mutually Exclusive HypeSquad Handling:** Since you can only hold one HypeSquad House badge at a time, all three houses share **1** claimable slot. If one house is availed, the other two display as **Switchable** instead of **Still Claimable**.

---

## 8. HypeSquad (`PROFILE & BADGES`)

Displays the three HypeSquad Houses side by side (**House of Bravery**, **House of Brilliance**, **House of Balance**) with emblems, taglines, traits, descriptions, and live membership sync (`CURRENT HOUSE`, `SWITCHABLE`, or `CLAIMABLE`), plus a **Leave House** button in the status banner.

> [!WARNING]
> Discord currently returns **`HTTP 405 Method Not Allowed`** on `POST /api/v9/hypesquad/online`, which disables joining or switching houses through the API. Leaving an existing house (`DELETE /api/v9/hypesquad/online`) remains active on Discord's backend.

---

## 9. Support & Hosting (`SUPPORT`)

A minimal, clean page featuring:
- 3-column feature strip (**24/7 Cloud Hosting**, **Custom Plans**, **Web Control Panel**).
- 4-step **Ticket Guide & Support Rules**.
- Direct links to the **Discord Support Server** and **Original GitHub Repository** (MIT License).

---

<div align="center">

**Prev:** [Getting Started](getting-started.md) | **Next:** [Terminal Mode Guide](terminal-mode.md)

</div>
