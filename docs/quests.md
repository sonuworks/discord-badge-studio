<div align="center">

# Quests Guide & Safe Completer

**Discord-Style Quests Hub, Nitro 1.2x Bonus, Paced Video Watcher & Real-Client Desktop Stand-Ins**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Home-10b981?style=flat-square" alt="Docs Home" /></a>
  <a href="orb-void.md"><img src="https://img.shields.io/badge/Spend%20Orbs-Orb%20Void%20Guide-8b5cf6?style=flat-square" alt="Orb Void Guide" /></a>
  <a href="desktop-app.md"><img src="https://img.shields.io/badge/Desktop-App%20Guide-22c55e?style=flat-square" alt="Desktop App Guide" /></a>
  <img src="https://img.shields.io/badge/Badge%20ID-14-38bdf8?style=flat-square" alt="Badge ID 14" />
</p>

</div>

---

## Quests Hub Overview

![Discord Badge Studio Quests Hub](https://media.discordapp.net/attachments/1403540020736032790/1588282427946569749/image.png?ex=6b3802c7&is=6b36b147&hm=95ab3f1764cc23d1cc7bcdb5ef1504ec21999d7623c70e5a61e9f49d98794590&format=webp&quality=lossless)

Located under **`MAXIMIZER -> Quests`**, the Quests hub mirrors Discord's native Quests layout while integrating directly with **Desktop Stand-Ins**, **Orb Void**, and your live **Dashboard**:

- **Tabs:** **All Quests** (claimed/finished quests appear cleanly at the bottom with `"You claimed this reward on MM/DD/YY"`), **Active**, and **Claimed Quests** with live counters.
- **Sorting & Filtering:** sort by `Suggested`, `Ending Soon`, `Highest Orbs`, or `Shortest First`; filter by `All Types`, `Orbs Rewards`, `Watch Video`, `Play on Desktop`, `Play Activity`, or `Stream on Desktop`.
- **Real Artwork & Logos:** resolves `hero`, `quest_bar_hero`, `logotype_dark`/`light`, and reward icons directly from `cdn.discordapp.com/quests/...`, automatically skipping Discord `"PLACEHOLDER"` entries.
- **Top-Right Orb Balance Pill:** displays your live Orb count (`/assets/orb.svg`) and jumps straight to **Orb Void** when clicked.
- **Dashboard Lifetime Counter:** pulls your exact profile badge total (for example, `119 Quests completed`) from **`GET /api/v9/users/@me/badges` (`badge_id: 14`)**.

---

## Nitro 1.2x (+20%) Orb Bonus

Discord automatically awards **20% more Orbs** to full Discord Nitro subscribers (**not** Nitro Basic or Classic):

| Subscription | `premium_type` | Multiplier | Base `200` Quest | Base `700` Quest |
| :--- | :---: | :---: | :---: | :---: |
| No Nitro / Free | `0` | `1.0x` | `200 Orbs` | `700 Orbs` |
| Nitro Classic | `1` | `1.0x` | `200 Orbs` | `700 Orbs` |
| **Full Nitro** | **`2`** | **`1.2x`** | **`240 Orbs`** | **`840 Orbs`** |
| Nitro Basic | `3` | `1.0x` | `200 Orbs` | `700 Orbs` |

When `premium_type == 2` is detected from `/api/v9/users/@me`, every Orb quest card displays the boosted reward count alongside a **`1.2x`** pill badge.

---

## Why This Completer Is Safer Than DevTools Scripts

Many public quest scripts (such as DevTools console snippets that patch `RunningGameStore` via webpack) inject code directly into the Discord client's memory. Discord Badge Studio takes a cleaner, real-client approach:

| Task Type | DevTools Webpack Snippets | Discord Badge Studio |
| :--- | :--- | :--- |
| **`PLAY_ON_DESKTOP`** | Patches internal `RunningGameStore` in Discord memory | Launches a harmless local **Stand-In executable** matching the real game binary name; your untouched **Discord Desktop app** detects it natively and sends genuine heartbeats |
| **`WATCH_VIDEO` / Mobile** | Fixed tight loop directly from DevTools | **Jittered real-time pacing** (`5.2s` to `7.8s` steps) routed through the centralized `RATE_LIMITER` with `429` backoff |
| **`PLAY_ACTIVITY`** | Unthrottled console fetch loop | Controlled `20s` heartbeat loop with `terminal: true` completion ping and clean stop support |
| **Captcha on Enroll / Claim** | Fails silently or asks user to switch tabs | Opens the **in-app visible hCaptcha popup** (`/captcha-widget`) and auto-retries as soon as you solve it |
| **Live Progress Sync** | Text logs in DevTools console | Dual-synced **Active Quest Banner** + card progress bar polled live (`force=1` every `10s`) and auto-stopped upon completion |

> [!CAUTION]
> Even with real-client Stand-Ins and jittered pacing, automating quests or calling internal `/api/v9/quests/*` endpoints carries Discord Terms of Service risk. Always use responsibly.

---

## Task Type Support Matrix

| Quest Task Type | Button Shown | How It Works |
| :--- | :--- | :--- |
| **`WATCH_VIDEO` / `WATCH_VIDEO_ON_MOBILE`** | **Finish Video** | Sends paced, jittered progress updates to `/quests/{id}/video-progress` until complete |
| **`PLAY_ON_DESKTOP`** | **Launch Stand-In** | Spawns a harmless background executable matching the game's real Windows binary name via `GamesController.start_standins()`; keep Discord Desktop open |
| **`PLAY_ACTIVITY`** | **Start Activity** | Sends paced `20s` heartbeats (`call:<channel_id>:1`) using your selected voice channel from Streaming Studio |
| **`STREAM_ON_DESKTOP`** | **Guide** | Manual step: join a VC with 1+ viewer in Discord Desktop and stream any window while Discord detects the game |
| **`ACHIEVEMENT_IN_ACTIVITY`** | **Guide** | Manual step: open the quest in Discord Desktop/Web, click **Launch Quest**, and complete the quick in-activity objective |

> [!TIP]
> **Smart Binary Selection (Fixing Launcher-First Games):**
> Some games (such as **Marvel Rivals**) list a launcher executable (`marvelrivals/marvelrivals_launcher.exe`) *before* the actual game executable (`win64/marvel-win64-shipping.exe`) in Discord's catalog. `identify_windows_binary()` in `backend/games.py` automatically ranks all `win32` entries and prefers real game / `*-shipping.exe` binaries over `launcher`, `updater`, `crash`, `helper`, `setup`, `install`, and `-test` executables.

---

## In-App hCaptcha Support

If Discord requests a captcha when you click **Accept Quest** or **Claim Reward**:

1. A centered verification window (`/captcha-widget`) pops up automatically inside your browser/app.
2. Complete the visible hCaptcha challenge yourself.
3. The app receives the token and automatically retries the enroll or claim request.

---

## Local API & Discord Endpoints

| Local Route | Method | Upstream Discord Endpoint | Purpose |
| :--- | :---: | :--- | :--- |
| `/api/quests?force=0\|1` | `GET` | `GET /api/v9/quests/@me` | Fetches quests, Nitro `1.2x` flag, Orb balance, and lifetime badge ID `14` total |
| `/api/quests/enroll` | `POST` | `POST /api/v9/quests/{id}/enroll` | Accepts a quest (supports `captcha_key` / `captcha_rqtoken`) |
| `/api/quests/start` | `POST` | `/video-progress`, `/heartbeat`, or Stand-In | Starts the paced finisher or real-client Desktop Stand-In |
| `/api/quests/stop` | `POST` | Local stop + `games.stop()` | Gracefully stops the active worker or Stand-In executable |
| `/api/quests/claim` | `POST` | `POST /api/v9/quests/{id}/claim-reward` | Claims reward (supports `captcha_key` / `captcha_rqtoken`) |

---

## Troubleshooting Quests

| Issue | Likely Cause | Fix |
| :--- | :--- | :--- |
| **Desktop Stand-In shows 0% in Discord** | Game Activity Detection off, Discord Desktop closed, or launcher-first binary | Confirm Discord Desktop is open with **Activity Privacy -> Share detected activity** ON, and restart `main.py` to pick up the smart binary picker |
| **`ACHIEVEMENT_IN_ACTIVITY` shows Guide** | Requires an actual in-game action inside Discord's Activity iframe | Open the quest in Discord Desktop/Web, click **Launch Quest**, and complete the short objective |
| **`PLAY_ACTIVITY` asks for a Channel ID** | No voice channel selected yet | Pick a voice channel in **Streaming Studio** (so `last_channel_id` is saved) and start again |
| **Banner stuck at 0% while card updates** | Fixed in current build | Restart `main.py` (App mode) so both the banner and card sync live from `/quests/@me` |
| **Captcha popup blocked** | Browser blocked the popup window | Allow popups for `127.0.0.1` and click **Accept Quest** / **Claim Reward** again |

---

<div align="center">

[Back to Documentation Home](README.md) · [Orb Void Guide](orb-void.md) · [Desktop App Guide](desktop-app.md)

</div>
