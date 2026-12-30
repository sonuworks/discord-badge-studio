<div align="center">

# Terminal Mode Guide

**Standalone CLI usage for `backend/games.py` and `backend/stream.py`**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="desktop-app.md"><img src="https://img.shields.io/badge/Prev-Desktop%20App-22c55e?style=flat-square" alt="Prev: Desktop App" /></a>
  <a href="architecture.md"><img src="https://img.shields.io/badge/Next-Architecture-8b5cf6?style=flat-square" alt="Next: Architecture" /></a>
</p>

</div>

---

## Launching Terminal Mode

You can launch either script through the `main.py` menu (`[2] Terminal`) or run them directly as Python modules:

```bash
# Interactive launcher menu -> choose [2] Terminal
python main.py

# Or run directly:
python -m backend.stream
python -m backend.games
python -m backend.profile
```

> [!NOTE]
> Both CLI scripts read and write the exact same **`session.json`**, **`gametime_progress.json`**, and **`stream_state.json`** files as the Desktop App, and share the same centralized **`RATE_LIMITER`** protection.

---

## Game Script (`backend/games.py`)

### Interactive Menu Options

| Option | Feature | Description |
| :---: | :--- | :--- |
| **1** | **Daily 24h Endpoint Run** | Submits `0.5h` (30 min) per title across up to `48` titles/day (`24.00h/day`), tracking progress in `gametime_progress.json`. |
| **2** | **Inspect Profile & Badges** | Queries `/users/{id}/profile` and `/users/@me/badges` for live progression stats. |
| **3** | **Desktop Stand-Ins** | Launches harmless dummy executables under real game filenames with `10m` pacing while Discord Desktop (or supported Linux clients) is open. |
| **4** | **Game Variety & Custom Claims** | Claims `100+` unique detectable titles (default `1h` per title, capped at `24h`). |
| **5** | **Refresh Credentials & Cookie** | Updates your token or base/Cloudflare cookies in `session.json`. |
| **6** | **Configure Executable Fingerprint** | Generates a Windows PE32+ executable fingerprint bound to your account snowflake. |

### Direct CLI Flags (Headless & Scheduling)

| Command | Action |
| :--- | :--- |
| `python -m backend.games --run` | Runs today's Daily 24h Game Time batch headlessly (uses a non-blocking lock file to prevent overlaps). |
| `python -m backend.games --install --at 09:00` | Installs a daily background task (`Windows Task Scheduler` or `Linux cron`) at `09:00` (24h `HH:MM`). |
| `python -m backend.games --status` | Prints current daily hours, catalog progress, total runs, and schedule status. |
| `python -m backend.games --remove` | Removes the scheduled task (and deletes `gametime_run.cmd` on Windows). |

> [!TIP]
> On Linux, `install_daily_schedule()` prints the exact `sys.executable` path in its `--remove` hint so Debian, Ubuntu, and Arch users don't hit missing `python` alias errors.

### Supported Discord Clients for Desktop Stand-Ins

| Platform | Supported Clients |
| :--- | :--- |
| **Windows** | `discord.exe`, `discordptb.exe`, `discordcanary.exe`, `discorddevelopment.exe` |
| **Linux / POSIX** | Official Discord (stable/PTB/Canary), **Discord Phoenix** (`discord-phoenix`), **Vesktop**, **Equibop**, **Legcord**, **ArmCord**, **WebCord** (with Rich Presence / `arRPC` enabled) |

---

## Stream Script (`backend/stream.py`)

### Interactive Menu Options

| Option | Feature | Description |
| :---: | :--- | :--- |
| **1** | **Start Live Stream** | Connects Gateway v9 + Voice WS v8 + Stream RTC v8, negotiates DAVE MLS E2EE, streams `assets/video.mp4` (or silent Opus fallback), uploads preview JPEGs every 5 min, and posts Go Live `/api/v9/science` lifecycle events. |
| **2** | **Inspect Profile & Badges** | Displays equipped badges and live tier progression. |
| **3** | **Configure / Toggle Alt Viewer** | Stores a secondary account token so the built-in Alt Watcher automatically joins your VC and watches via `OP 20`. |
| **4 / 5** | **Update Token / Credentials** | Refreshes your Main Discord Token or cookies in `session.json`. |

### Streaming Requirements Checklist

1. **1+ Viewer in Voice Channel:** Keep a friend or your configured Alt Viewer (`Option 3`) in the channel so Discord registers media consumption (`rx`).
2. **Data & Privacy Consent ON:** In CLI mode, `backend/stream.py` checks `/users/@me/consent` and prints a warning if `personalization` or `usage_statistics` is OFF. Turn both ON in Discord **User Settings -> Data & Privacy** (or via the Desktop App's Configuration tab).
3. **Custom Video (Optional):** Replace `assets/video.mp4` with any local video file (requires `ffmpeg` in `PATH`) to broadcast it while farming hours.

---

## Feature Parity: Desktop App vs Terminal Mode

| Feature | Desktop App | Terminal Mode |
| :--- | :---: | :---: |
| Daily 24h Endpoint (`0.5h` × `48`) | Yes | Yes |
| Desktop Stand-Ins (`10m` pacing) | Yes | Yes |
| Game Variety Booster (`1h` default) | Yes | Yes |
| Executable Fingerprint Generator | Yes | Yes |
| Go Live Voice v8 + DAVE MLS + Alt Watcher | Yes | Yes |
| Live Rate Guard (`RATE_LIMITER`) | Yes | Yes |
| Auto-Enable `/users/@me/consent` | **Yes** | Warning only |
| Interactive Badge Studio Library | **Yes** | No |
| HypeSquad House Inspector | **Yes** | No |
| Live SSE Console & Dual Donut Dashboard | **Yes** | No |

---

<div align="center">

**Prev:** [Desktop App Guide](desktop-app.md) | **Next:** [Architecture & API](architecture.md)

</div>
