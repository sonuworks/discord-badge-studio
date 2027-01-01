<div align="center">

# Discord Badge Studio

**All-in-one desktop control center & pure Python CLI engine for Discord profile badges**

<p align="center">
  <a href="https://discord.gg/rRsZZNzaqh"><img src="https://img.shields.io/badge/Discord-Join%20Support-5865F2?style=for-the-badge&logo=discord&logoColor=white" alt="Discord Support" /></a>
  <a href="https://youtu.be/d7OfBuXf0HQ"><img src="https://img.shields.io/badge/YouTube-Full%20Walkthrough-FF0000?style=for-the-badge&logo=youtube&logoColor=white" alt="YouTube Walkthrough" /></a>
  <a href="docs/README.md"><img src="https://img.shields.io/badge/Full-Documentation-10b981?style=for-the-badge&logo=readthedocs&logoColor=white" alt="Documentation" /></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python Version" /></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-success?style=for-the-badge" alt="License: MIT" /></a>
</p>

<p align="center">
  <a href="#choice-1-desktop-app-recommended--default"><img src="https://img.shields.io/badge/Desktop%20Studio-GUI%20%2B%20Badge%20Library-22c55e?style=for-the-badge" alt="Desktop Studio" /></a>
  <a href="#choice-2-terminal-mode-cli-scripts"><img src="https://img.shields.io/badge/Terminal%20Mode-Stream%20%26%20Game%20CLI-0ea5e9?style=for-the-badge" alt="Terminal Mode" /></a>
  <a href="#badges-supported--tiers"><img src="https://img.shields.io/badge/Badges-Game%20Time%20%7C%20Variety%20%7C%20Streaming-success?style=for-the-badge" alt="Supported Badges" /></a>
</p>

<p align="center">
  <a href="https://youtu.be/d7OfBuXf0HQ">
    <img src="assets/youtube_thumbnail.png" alt="Watch Discord Badge Studio Walkthrough on YouTube" width="480" />
  </a>
</p>

<p align="center">
  Track, explore, and level up your <b>Game Time</b>, <b>Game Variety</b>, <b>Streaming</b>, and <b>Orb Void</b> badges, and complete <b>Discord Quests</b> safely through either the full <b>Desktop App</b> or standalone <b>Terminal Scripts</b> powered by Discord's telemetry endpoint (<code>/api/v9/science</code>) and Voice Gateway v8 + DAVE E2EE protocol.
</p>

*Python 3.10+ • Desktop App & CLI Launcher (`main.py`) • Shared `session.json` state*

</div>

---

## Contents

- [Quick Start (`launch_app.bat` / `main.py`)](#quick-start-launch_appbat--mainpy)
- [Choice 1: Desktop App (Recommended / Default)](#choice-1-desktop-app-recommended--default)
- [Choice 2: Terminal Mode (CLI Scripts)](#choice-2-terminal-mode-cli-scripts)
  - [1. Maximize Game Time & Game Variety Badges (`backend/games.py`)](#1-maximize-game-time--game-variety-badges-backendgamespy)
  - [2. Maximize Stream Time Badge (`backend/stream.py`)](#2-maximize-stream-time-badge-backendstreampy)
  - [Live Profile & Badge Inspection (Both Scripts)](#live-profile--badge-inspection-both-scripts)
- [How to Obtain Credentials](#how-to-obtain-credentials)
  - [Step 1: Discord Account Token](#step-1-discord-account-token)
  - [Step 2: Cloudflare Clearance Cookie (`cf_clearance`)](#step-2-cloudflare-clearance-cookie-cf_clearance)
- [Badges Supported & Tiers](#badges-supported--tiers)
- [Project Structure](#project-structure)
- [24/7 AFK Cloud Hosting](#247-afk-cloud-hosting)
- [Trust & Account Risk Disclosure](#trust--account-risk-disclosure)
- [License & Attribution](#license--attribution)

---

## Quick Start (`launch_app.bat` / `main.py`)

### 1. Check or Install Python 3.10+
Open a terminal (`cmd` / PowerShell / Terminal) and check if Python is installed:
```bash
python --version
```
If it says *"python is not recognized"* or shows a version older than **3.10**:
- **Windows:** Download Python from **[python.org/downloads](https://www.python.org/downloads/)** (or run `winget install Python.Python.3.12`). **Important:** check **"Add python.exe to PATH"** at the bottom of the installer before clicking *Install Now*, then reopen your terminal.
- **macOS:** `brew install python` (or install from [python.org/downloads](https://www.python.org/downloads/)).
- **Linux (Ubuntu/Debian):** `sudo apt update && sudo apt install -y python3 python3-pip`

### 2. Install Requirements
Inside the project folder, run:
```bash
pip install -r requirements.txt
```
*(Installs `cryptography` for AES-256-GCM transport encryption and `dave.py` for Discord DAVE E2EE. **FFmpeg** on `PATH` is optional and only needed for real video playback in Streaming Studio.)*

### 3. Launch the Menu
- **Windows (easiest):** Double-click **`launch_app.bat`** (auto-checks dependencies and launches `main.py`).
- **Any OS:** Run **`python main.py`**.

`main.py` opens a clean mode-selection menu:

```text
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  DISCORD BADGE STUDIO  / Select Mode
  ──────────────────────────────────────────────────────────────

    [1]  App   [RECOMMENDED]
         Full desktop studio with UI, Badge Library & HypeSquad

    [2]  Terminal
         Run standalone Stream or Game CLI scripts

  ──────────────────────────────────────────────────────────────
  Press ENTER for default (App)
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

- Press **`ENTER`** (or **`1`**) to launch the **Desktop App**.
- Enter **`2`** to open the **Terminal Scripts** sub-menu (`[1] Stream Script` or `[2] Game Script`).

> **Full Video Walkthrough:** [Watch Discord Badge Studio on YouTube](https://youtu.be/d7OfBuXf0HQ)

---

## Choice 1: Desktop App (Recommended / Default)

Choosing **`[1] App`** (or pressing `ENTER`) automatically starts the local backend server and opens the Discord Badge Studio desktop window (Edge/Chrome app mode, with browser fallback). Closing the window cleanly stops active pipelines and shuts down the backend.

### Sidebar Sections
### **Dashboard (`WORKSPACE`)**
![Discord Badge Studio Dashboard](https://media.discordapp.net/attachments/1403540020736032790/1588273357177098405/image.png?ex=6b37fa55&is=6b36a8d5&hm=ac4216d3eff841f38984ba1bce441ad31f41a9bacb147b78ecc307e02832ec6c&format=webp&quality=lossless&width=1536&height=821)
  - Real-time KPI cards: **Game Variety**, **Game Time**, **Streaming Hours**, and **Auth & Engine Readiness**.
  - **Badge Progression Breakdown:** Dual donut view separating **Live Profile (Discord API)** stats from **Claimed in This App** stats.
  - **Discord Orb Balance Card** (`/assets/orb.svg`, live from `/virtual-currency/balance`), **Quests Completed Card** (`/assets/quest.png`, lifetime total from `badge_id: 14`), **Live Telemetry Activity Pulse**, embedded **Console**, and **Badge Stack**.
  - **Top-Right Cylindrical Login Pill:** Shows **`Log In`** when signed out, or your circular **avatar + display name** when signed in with an account popover listing **Main (`MAIN`)** and **Alt Viewer (`ALT`)**, **Add/Replace Alt**, and **Log Out**.

### **Streaming Studio (`MAXIMIZER`)**
![Discord Badge Studio Streaming Studio](https://media.discordapp.net/attachments/1403540020736032790/1588273726988755076/image.png?ex=6b37faad&is=6b36a92d&hm=041162bebdeb3a7cf11ff012ad7b58992364573c1efb951c0745002d55fd7e89&format=webp&quality=lossless&width=1536&height=819)
  - Live 5-node signal path (**Gateway v9**, **Voice WS v8**, **Stream RTC v8**, **SFU & /science**, **Alt Watcher Rx**) with hover tooltips.
  - **Server & Voice Channel Explorer**, live counters (`Counted Hours`, `Wall Elapsed`, `Active Viewers`, `SFU Pixel Demand`), technical telemetry, **10h auto-flush** cycle timer, and automated **Alt Watcher (`OP 20`)**.

### **Games Studio (`MAXIMIZER`)**
![Discord Badge Studio Games Studio](https://media.discordapp.net/attachments/1403540020736032790/1588273863790428160/image.png?ex=6b37facd&is=6b36a94d&hm=84fc3257149c269b9eb48d6739e20f482db59f0af70b6c3a45dfca40b4273606&format=webp&quality=lossless)
  - Neumorphism + liquid glass layout with dual animated 10-tier progress tracks for **Game Time** and **Game Variety**.
  - Tab order: **1. Game Variety Booster & Fingerprint** (default), **2. Desktop Stand-Ins Mode** (smart binary ranking skips launcher executables in favor of real game binaries like `win64/marvel-win64-shipping.exe`), **3. Daily 24h Endpoint Mode** (`0.5h` × `48` = `24.00h/day` + OS auto-schedule).

### **Orb Void (`MAXIMIZER`)** · [Full Guide](docs/orb-void.md)
![Discord Badge Studio Orb Void](https://media.discordapp.net/attachments/1403540020736032790/1588275396548497568/image.png?ex=6b37fc3b&is=6b36aabb&hm=9b4877c2efe10e21ec5e338623a97d3b5e7f393013e846f1e5687d412f4e2a88&format=webp&quality=lossless&width=1536&height=818)
  - *Note: Discord is currently rolling out **Orb Void** to **select accounts only** (`HTTP 403/404` indicates rollout-gated).*
  - Live **Orb Balance**, **Orbs Thrown** (`badge_id: 23`), **10-tier liquid green badge track** (**Eclipse** `1` -> **Quasar** `500,000`), clear `to throw` vs `to earn` projection, preset chips, confirmation receipt modal, endpoint diagnostics, and session activity log.

### **Quests (`MAXIMIZER`)** · [Full Guide](docs/quests.md)
![Discord Badge Studio Quests](https://media.discordapp.net/attachments/1403540020736032790/1588282427946569749/image.png?ex=6b3802c7&is=6b36b147&hm=95ab3f1764cc23d1cc7bcdb5ef1504ec21999d7623c70e5a61e9f49d98794590&format=webp&quality=lossless)
  - Discord-style Quests hub with **All Quests** (claimed quests listed at the bottom with claim date), **Active**, and **Claimed Quests** tabs, real CDN hero banners/logos, **Nitro 1.2x (+20%)** bonus pill (full Nitro `premium_type == 2` only), and **in-app hCaptcha popup** if Discord challenges accept/claim.
  - Safer than DevTools webpack scripts: uses **harmless real-client Desktop Stand-Ins** for `PLAY_ON_DESKTOP` (native Discord Desktop detection) and **jittered real-time pacing** (`5.2s-7.8s` steps) for `WATCH_VIDEO` quests.

### **Sign In with Discord Modal**
![Discord Badge Studio Login Modal](https://media.discordapp.net/attachments/1403540020736032790/1588283298306592808/image.png?ex=6b380397&is=6b36b217&hm=b584b8b3f261ffef184ff2f16a48b16c6df65eb3519e5f2e4a44d9ef88fe28c3&format=webp&quality=lossless&width=1280&height=771)
  - Accessible from the **top-right Login Pill** and **Configuration -> Connected Discord Accounts**.
  - Supports **Main** & **Alt Viewer** slots, visible **hCaptcha** popup, **new login location email verification**, and smooth **2FA (TOTP)**. Passwords are never stored, and all supporting cookies/tokens are generated automatically inside the app after login.

- **Live Console (`MAXIMIZER`)**
  - Unified real-time SSE logs across Games, Voice v8, DAVE MLS, Alt Watcher, Quests, Orb Void, Science, Rate Guard, and Profile with category filters, search, copy, `.log` export, and clear.
- **Configuration (`MAXIMIZER`)**
  - **Connected Discord Accounts** (`MAIN` & `ALT` cards with avatar, Replace, and Log Out), Preferences (`Mask Tokens in Console`, `Auto-Fetch Base Cookies`), **Discord Settings (Data & Privacy)** auto-consent toggles, and full **`session.json`** credential controls.
- **Profile (`PROFILE & BADGES`)**
  - Inspect your own or any Discord User ID's banner, avatar, legacy username, mutuals, equipped badges, and tier progress bars.
- **Badge Studio (`PROFILE & BADGES`)**
  - Complete Discord badge library including all **10 Orb Void tiers** (`badge_id: 23`), animated emerald loading splash, live account sync banner, glowing metric pedestals, pinned category rail, List/Grid toggle, sticky Detail Inspector, tier roadmaps, rarity estimates, and step-by-step claim guides.
- **HypeSquad (`PROFILE & BADGES`)**
  - Displays **House of Bravery**, **House of Brilliance**, and **House of Balance** with current-house sync and **Leave House** action. *(Note: Discord currently returns `HTTP 405 Method Not Allowed` for joining/switching via `POST /api/v9/hypesquad/online`, while `DELETE` remains active.)*
- **Support & Hosting (`SUPPORT`)**
  - Minimal overview of 24/7 Cloud Hosting, Custom Plans, and Web Control Panel, plus ticket rules and official Discord & GitHub links.

---

## Choice 2: Terminal Mode (CLI Scripts)

Choosing **`[2] Terminal`** in `main.py` opens the CLI sub-menu:
- **`[1] Stream Script`** (runs `python -m backend.stream`)
- **`[2] Game Script`** (runs `python -m backend.games`)

You can also invoke either module directly from your terminal. Both share the exact same `session.json`, `gametime_progress.json`, `stream_state.json`, and centralized `RATE_LIMITER` as the Desktop App.

---

### 1. Maximize Game Time & Game Variety Badges (`backend/games.py`)

> [!IMPORTANT]
> **Why Bulk Playtime Was Patched (24h/Day Server Cap):**
> Discord patched `/api/v9/science` to enforce a hard **24 hours/day** server-side cap on Game Time (and 24h max per session). Sending 5,000+ hours at once now credits **Game Variety** only, while ignoring excess Game Time hours. Use **Option 1** or **Option 3** below to accumulate Game Time consistently within Discord's limits.

Run the game maximizer via `main.py` (`2` -> `2`) or directly:
```bash
python -m backend.games
```

- **Option 1 · Level Game Time (Daily 24h Endpoint Run, No Discord App Needed):**
  - Sends **0.5h (30 min)** per title across **48 titles/day** (`24.00h/day`, right at Discord's 24h/day cap) and tracks daily progress in `gametime_progress.json`.
  - *Note:* Pure `/api/v9/science` Game Time hours may not register on all accounts; **Desktop Stand-Ins (Option 3)** is recommended for guaranteed Game Time hours.
  - Optionally install a daily background schedule (`Windows Task Scheduler` or `Linux cron`) directly from the menu or via CLI:
    ```bash
    python -m backend.games --run              # Run today's 24h batch headlessly
    python -m backend.games --install --at 09:00
    python -m backend.games --status           # Check daily progress & schedule
    python -m backend.games --remove           # Remove daily task (cleans gametime_run.cmd on Windows)
    ```
- **Option 3 · Level Game Time (Desktop Stand-Ins, Recommended for Guaranteed Hours):**
  - Runs harmless stub executables disguised under real detectable game filenames one by one (`10-minute` start pacing, `24h` max per game) while Discord Desktop (or Vesktop, Equibop, Legcord, ArmCord, WebCord, Phoenix) is open.
- **Option 4 · Level Game Variety & Custom Claims:**
  - Claims **100+ unique detectable titles** (default `1h` per title, capped at `24h`) to unlock **Tier 10 Game Variety** quickly.
- **Option 2 · Inspect Discord Profile & Live Badge Progress:**
  - Queries both `/users/{id}/profile` and `/users/@me/badges` to check real-time tier progress across Game Time, Game Variety, Streaming, and Account Age.

> [!NOTE]
> **Executable Fingerprint:**
> You can configure an authentic local Windows PE32+ executable signature anytime via **Option 6** (`Configure Executable Fingerprint`) for maximum client legitimacy.

---

### 2. Maximize Stream Time Badge (`backend/stream.py`)

> [!NOTE]
> **Why Streaming Badges Require Gateway Broadcasting:**
> Discord's **Streaming Badge** is strictly server-verified by Discord media workers (SFU/RTC):
> - Client telemetry alone (`/science`) returns HTTP 204 but is **ignored** by the streaming badge counter.
> - The streaming badge requires an **active Voice Gateway session** with Opcode 18 `STREAM_CREATE` and continuous keepalive frames.
> - `backend/stream.py` handles this entire handshake headlessly in pure Python with **0% GPU and minimal CPU**.

> [!IMPORTANT]
> **2 Critical Requirements for Stream Time to Accumulate:**
> 1. **At Least 1 Viewer / Alt Account in the Voice Channel:** Discord's official badge policy requires that you share your screen with **at least one other person** present in the voice channel or call. If you stream alone (0 viewers), Discord ignores the session and **will NOT count hours**.
> 2. **Data & Privacy Toggles Enabled:** Both **"Use data to improve Discord"** (`usage_statistics`) and **"Use data to personalize my Discord experience"** (`personalization`) must be **ON** in *User Settings -> Data & Privacy*. *(The Desktop App toggles both automatically; in CLI mode, turn them ON in Discord Settings or in Configuration.)*

Run the stream maximizer via `main.py` (`2` -> `1`) or directly:
```bash
python -m backend.stream
```

#### Option 1: Start Live Stream (Real Video/Audio Broadcast)
1. Select **Option 1** from the menu.
2. Enter your **Server (Guild) ID** and **Voice Channel ID** (where your account has permission to join and stream).
3. The engine automatically executes the complete 3-connection protocol:
   - **Main Gateway (v9):** Authenticates (`op 41` + `op 2`) and sends Opcode 4 (`flags: 2`) to join the channel after checking `/@me/consent` and polling `/@me/badges`.
   - **Voice Gateway (v8):** Connects to the voice server (`/?v=8`), tracks `seq_ack` + `media_session_id`, performs UDP IP Discovery + 5s keepalives, and initializes DAVE E2EE.
   - **Stream Gateway (v8) & Go Live Science:** Sends Opcode 18 (`STREAM_CREATE`), connects to the stream media server, streams `assets/video.mp4` (or Opus silence fallback), uploads preview JPEGs every 20m, and posts Go Live `/api/v9/science` start/transition/10h-cycle-end telemetry.
   - **DAVE MLS Protocol & RTCP Sync:** Real-time key negotiation (`dave.py`) and 1-second RTCP Sender Reports allow viewers on **both PC and mobile devices (iOS/Android)** to watch smoothly.
4. Press **Enter** at any time to gracefully end the stream and save accumulated hours.
5. **Custom Video Streamer:** Replace `assets/video.mp4` with your own local video to broadcast it directly to friends while accumulating hours.

#### Option 3: Automated Alt Viewer (Self-Contained Hour Farming)
1. Select **Option 3** from the menu (`Configure / Toggle Alt Viewer`).
2. Enter a secondary Discord account token (your alt account).
3. When Option 1 starts streaming, the engine automatically commands the alt account to join the voice channel, watch the Go Live stream via Opcode 20, and keep hour accumulation active 24/7.

---

### Live Profile & Badge Inspection (Both Scripts)

You can query your live Discord profile data and equipped badges at any time by selecting:
- **Option 2** in `backend/games.py` (`Inspect Discord Profile & Badges`)
- **Option 2** in `backend/stream.py` (`Inspect Discord Profile & Badges`)

This queries `https://discord.com/api/v9/users/{user_id}/profile` and `/users/@me/badges` to display your display name, snowflake ID, equipped badges, and live tier progress.

> [!IMPORTANT]
> **Badge Synchronization Period (24h to 48h):**
> Discord calculates badge upgrades during scheduled analytics aggregation cycles (typically within **24 to 48 hours**).

---

## How to Obtain Credentials

Before running jobs, grab your Discord authorization token (and optionally your `cf_clearance` cookie if Cloudflare blocks requests with `HTTP 403`).

### Step 1: Sign In via Tool (Recommended) or Copy Token

> [!TIP]
> **Recommended:** Use **Configuration -> SIGN IN WITH DISCORD (DEDICATED SESSION)** with your **Email + Password + 2FA** instead of copying a browser token. It mints a separate session token just for this tool, preventing Discord from logging out your Chrome/Opera browser or returning `HTTP 401` / `Gateway 4004`.

- **Non-2FA new location email:** Open the verification link Discord emails you, then click **SIGN IN** again.
- **Captcha / 2FA:** Complete the visible popup hCaptcha and/or enter your 6-digit authenticator code when prompted.

**Manual browser token fallback:**
1. Open Discord in your web browser and go to **[https://discord.com/channels/@me](https://discord.com/channels/@me)**.
2. Press `Ctrl + Shift + I` (`Cmd + Option + I` on macOS) to open Developer Tools.
3. Switch to the **Network** tab and filter by `science` or `messages?limit=10`.
4. Click any outgoing request -> **Headers** -> **Request Headers** -> copy the value of **`authorization`**.

### Step 2: Cloudflare Clearance Cookie (`cf_clearance`)
Base cookies (`__dcfduid` and `__sdcfduid`) are fetched automatically and are sufficient for most sessions. Only copy `cf_clearance` if you hit `HTTP 403`:

- **Via Application Tab (Recommended):** DevTools -> **Application** (or **Storage** in Firefox) -> **Cookies** -> `https://discord.com` -> copy **`cf_clearance`**.
- **Via Network Tab:** Click any filtered `science` request -> **Request Headers** -> copy `cf_clearance=...` from `cookie` (or paste the full cookie header).

> [!TIP]
> Credentials are saved locally to `session.json` and shared automatically between the Desktop App and both Terminal scripts. Never commit or share `session.json`, `.env`, or `.studio_browser_profile/`.

---

## Badges Supported & Tiers

| Badge | Criteria | Maximum Milestone | Progression Track |
| :--- | :--- | :--- | :--- |
| **Game Time** | Cumulative hours spent playing detectable games | **5,000+ hours** | 10 progressive tiers (Casual -> Eternal) |
| **Game Variety** | Count of unique detectable games launched | **100+ games** | 10 progressive tiers (Sampler -> Universalist) |
| **Streaming** | Hours spent streaming video in voice channels | **5,000+ hours** | 10 progressive tiers (Newcomer -> Phenomenon) |
| **Orb Void** *(select rollout)* | Discord Orbs permanently thrown into the Void | **500,000 Orbs** | 10 progressive tiers (Eclipse -> Quasar) |
| **Quests** | Official Discord Quests completed (lifetime badge ID `14`) | **Unlimited** | Lifetime completion counter + Orb rewards (`1.2x` Nitro) |

<details>
<summary><b>View Streaming Badge Tiers (Click to expand)</b></summary>

| Tier | Name | Target Hours |
| :---: | :--- | :---: |
| **1** | Newcomer | 1 hour |
| **2** | Fledgling | 5 hours |
| **3** | Breakout | 20 hours |
| **4** | Standout | 75 hours |
| **5** | Trendsetter | 150 hours |
| **6** | Headliner | 300 hours |
| **7** | Star | 500 hours |
| **8** | Sensation | 1,000 hours |
| **9** | Visionary | 2,000 hours |
| **10** | Phenomenon | 5,000 hours |

</details>

---

## Project Structure

```text
discord-badge-studio/
├── main.py 
├── launch_app.bat
├── requirements.txt
├── app/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── backend/
│   ├── server.py
│   ├── engines.py
│   ├── games.py
│   ├── stream.py
│   ├── profile.py
│   ├── badge_catalog.py
│   ├── badge_assets.py
│   ├── rate_limiter.py
│   └── error_handler.py
└── assets/
```

Runtime files (`session.json`, `gametime_progress.json`, `stream_state.json`, `gui_prefs.json`, `.studio_browser_profile/`, `.env`) are **auto-generated** on first run.

---

## 24/7 AFK Cloud Hosting

Running Discord Badge Studio locally is 100% free while your device is powered on. If you want non-stop 24/7 streaming and game hours without keeping your PC running:

- **Tailored Hour Plans:** Flexible packages matched to your target badge tier.
- **Enterprise 24/7 Uptime:** Dedicated instances with zero disconnects.
- **Full Web Control Panel:** Start, stop, monitor, and track badge progress anytime.

**[Join the Support Server](https://discord.gg/rRsZZNzaqh)** and open a ticket for custom hosting setup.

---

## Trust & Account Risk Disclosure

> [!CAUTION]
> **Account Violation & Platform Manipulation Warning:**
> Automating user accounts, dispatching synthetic analytics telemetry, or operating headless streaming clients violates Discord's [Terms of Service](https://discord.com/terms) and [Community Guidelines](https://discord.com/guidelines). You risk account violations, standing strikes, session invalidation (`HTTP 401` / `Gateway 4004`), or suspensions. Always test on secondary/alt accounts first and never share your tokens or cookies publicly.

| Tool | Core Mechanism | Primary Detection Vector | Risk Level | Risk Score |
| :--- | :--- | :--- | :---: | :---: |
| **`stream.py`** (Stream Maximizer) | Real-Time Voice Gateway & UDP Media Stream | Unnatural 24/7 uptime without user interaction | **Low Risk** | <img src="assets/risk_stream.svg" alt="20% Low Risk" height="24" /> |
| **`games.py`** (Game Maximizer) | Synthetic Science Telemetry Ingestion | Data warehouse statistical anomaly audits | **Moderate Risk** | <img src="assets/risk_games.svg" alt="62% Moderate Risk" height="24" /> |

**Best Practices:**
- Keep **Mask Tokens in Console** enabled in Configuration before sharing screenshots or logs.
- Prefer **Desktop Stand-Ins** for Game Time on accounts that experience token revocations.
- Stream inside your own private server with an alt viewer rather than public servers, and take realistic breaks between long sessions.

---

## License & Attribution

© **sonuworks**. Discord Badge Studio, including the desktop application, Streaming & Games Studio, Badge Studio, Game Time & Streaming engine, and all supporting modules, is developed and maintained by **[sonuworks](https://github.com/sonuworks)**.
<br>
<sub><sub><sub><sub><sub>The game variety engine (backend/games.py) is based on original work by <a href="https://github.com/revere-group">revere-group</a>.</sub></sub></sub></sub></sub>

---

<div align="center">

[![Discord Support](https://img.shields.io/badge/Discord-Join%20Support%20Server-5865F2?style=for-the-badge&logo=discord&logoColor=white)](https://discord.gg/rRsZZNzaqh)

Released under the [MIT License](LICENSE).

</div>
