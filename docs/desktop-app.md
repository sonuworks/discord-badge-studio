<div align="center">

# Desktop App Guide

**Complete visual walkthrough of every section inside Discord Badge Studio**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Home-10b981?style=flat-square" alt="Docs Home" /></a>
  <a href="orb-void.md"><img src="https://img.shields.io/badge/Orb%20Void-Guide-8b5cf6?style=flat-square" alt="Orb Void Guide" /></a>
  <a href="quests.md"><img src="https://img.shields.io/badge/Quests-Guide-38bdf8?style=flat-square" alt="Quests Guide" /></a>
  <a href="getting-started.md"><img src="https://img.shields.io/badge/Getting-Started-22c55e?style=flat-square" alt="Getting Started" /></a>
</p>

</div>

---

## Navigation Overview

The desktop app launches automatically when you double-click **`launch_app.bat`** or run **`python main.py`** and press **`ENTER`** (or **`1`**). The sidebar groups every tool into four clean sections:

| Category | Sections |
| :--- | :--- |
| **WORKSPACE** | Dashboard |
| **MAXIMIZER** | Streaming Studio, Games Studio, Orb Void, Quests, Live Console, Configuration |
| **PROFILE & BADGES** | Profile, Badge Studio, HypeSquad |
| **SUPPORT** | Support & Hosting |

In the **top-right corner** of every screen sits the cylindrical **Login State Pill**:
- **Logged out:** themed emerald **`Log In`** button with the Discord logo.
- **Logged in:** circular **avatar (`pfp`)**, online dot, and **display name**. Clicking opens a solid dropdown showing your **Main (`MAIN`)** account, any connected **Alt Viewer (`ALT`)** account with its own logout button, **Add / Replace Alt Account**, and **Log Out**.

---

## 1. Dashboard (`WORKSPACE`)

![Discord Badge Studio Dashboard](https://media.discordapp.net/attachments/1403540020736032790/1588273357177098405/image.png?ex=6b37fa55&is=6b36a8d5&hm=ac4216d3eff841f38984ba1bce441ad31f41a9bacb147b78ecc307e02832ec6c&format=webp&quality=lossless&width=1536&height=821)

- **Top KPI Row:** live **Game Variety**, **Game Time**, **Streaming Hours**, and **Auth & Engine Readiness**.
- **Badge Progression Breakdown:** dual donut view separating **Live Profile (Discord API)** numbers from **Claimed in This App** stats.
- **Discord Orb Balance Card:** styled in official Discord Orbs indigo/violet/cyan colors with `/assets/orb.svg`, inline refresh button, and click-to-open **Orb Void**.
- **Quests Completed Card:** styled in Quest badge ice-cyan/periwinkle colors with `/assets/quest.png`, showing your **lifetime total completed quests** directly from `GET /api/v9/users/@me/badges` (`badge_id: 14`), plus `X active · Y available`, inline refresh, and click-to-open **Quests**.
- **Live Telemetry Activity Pulse:** real-time status pills for Rate Guard, Science, and Stream v8.
- **Embedded Console & Badge Stack:** quick telemetry feed right inside the overview.

---

## 2. Streaming Studio (`MAXIMIZER`)

![Discord Badge Studio Streaming Studio](https://media.discordapp.net/attachments/1403540020736032790/1588273726988755076/image.png?ex=6b37faad&is=6b36a92d&hm=041162bebdeb3a7cf11ff012ad7b58992364573c1efb951c0745002d55fd7e89&format=webp&quality=lossless&width=1536&height=819)

- **5-Node Signal Path:** lights up live from **Gateway v9** -> **Voice WS v8** -> **Stream RTC v8** -> **SFU & /science** -> **Alt Watcher Rx**. Hover any node to inspect the full endpoint or stream ID.
- **Server & Voice Channel Explorer:** filter guilds, click to inspect Voice/Stage channels, and see live WebSocket timing.
- **Live Counters & Privacy Consent:** tracks `Counted Hours`, `Wall Elapsed`, `Active Viewers`, `SFU Pixel Demand`, DAVE MLS status, `Science HTTP 204`, `@me/badges` baseline, and the **10-hour auto-flush** cycle timer.
- **Auto-Consent Check:** automatically checks and enables Discord Data & Privacy toggles before starting a broadcast.

---

## 3. Games Studio (`MAXIMIZER`)

Redesigned with a cohesive **neumorphism + liquid glass** theme and dual animated 10-tier progress tracks for **Game Time** and **Game Variety**.

Tabs are ordered from fastest/primary to scheduled daily runs:

### Tab 1: Game Variety Booster & Fingerprint *(Default)*
![Game Studio Variety and Fingerprint](https://media.discordapp.net/attachments/1403540020736032790/1588273863790428160/image.png?ex=6b37facd&is=6b36a94d&hm=84fc3257149c269b9eb48d6739e20f482db59f0af70b6c3a45dfca40b4273606&format=webp&quality=lossless)

- Claim unique detectable game titles (default `1h` per title) to reach **Tier 10 Universalist (100+ games)**.
- Displays a **COMPLETED** banner and toast popup when the batch finishes.
- Generates a 32-char BLAKE2s executable fingerprint for realistic telemetry payloads.

### Tab 2: Desktop Stand-Ins Mode
![Game Studio Desktop Stand-Ins](https://media.discordapp.net/attachments/1403540020736032790/1588274023098351816/image.png?ex=6b37faf3&is=6b36a973&hm=10f7cf5a9716294769a4355ded6baeaf45522c23eb4daba3170c7c021d6b4ffc&format=webp&quality=lossless&width=1536&height=825)

- Launches harmless zero-GPU background executables under real detectable game binary names so **Discord Desktop** (or Vesktop, Equibop, Legcord, ArmCord, WebCord, Phoenix) detects gameplay natively.
- Uses **smart binary ranking** (`identify_windows_binary()` in `backend/games.py`) to skip `*_launcher.exe`, `updater`, `crash`, and `-test` binaries in favor of real game / `*-shipping.exe` executables (for example, `win64/marvel-win64-shipping.exe` for Marvel Rivals).
- Shows live child processes, PID, and elapsed duration.

### Tab 3: Daily 24h Endpoint Mode
![Game Studio Daily 24h Endpoint](https://media.discordapp.net/attachments/1403540020736032790/1588274350921089175/image.png?ex=6b37fb41&is=6b36a9c1&hm=1076ac5e8842f094bfec6c5cebdff68cb516875c4b8f7837c20cd57c835f16e2&format=webp&quality=lossless&width=768&height=409)

- Sends **`0.5h` × `48` titles = `24.00h/day`** (matching Discord's 24h/day server cap) with daily progress tracked in `gametime_progress.json`.
- Includes one-click **Install / Remove Daily OS Schedule** (Windows Task Scheduler / Linux cron).
- *Note: Pure `/api/v9/science` Game Time may not register on every account. Use **Desktop Stand-Ins Mode** for guaranteed Game Time hours.*

---

## 4. Orb Void (`MAXIMIZER`)

> For complete tier tables, API payloads, and rollout details, see the dedicated **[Orb Void Guide](orb-void.md)**.

![Orb Void Main View](https://media.discordapp.net/attachments/1403540020736032790/1588275396548497568/image.png?ex=6b37fc3b&is=6b36aabb&hm=9b4877c2efe10e21ec5e338623a97d3b5e7f393013e846f1e5687d412f4e2a88&format=webp&quality=lossless&width=1536&height=818)

- **Select Account Rollout:** Works only on Discord accounts enrolled in the Void badge rollout (`HTTP 403`/`404` indicates rollout-gated).
- **Top Hero Void Badge Track:** Animated **liquid green** bar measuring unlocked tiers **out of 10** (`Tier 5 · Protostar` = `50%`) with 10 clickable tier chips (`1` to `500K`).
- **Clear Math Display:** Clearly distinguishes **`to throw`** (`threshold - thrown`) from **`to earn`** (`threshold - (thrown + balance)`).
- **Endpoint Diagnostics & Activity:** Live Balance API and Badges API (ID `23`) health indicators, profile visibility, copyable Sink ID, and transfer log.

### Confirmation Receipt Modal
![Orb Void Confirmation Receipt](https://media.discordapp.net/attachments/1403540020736032790/1588276057407094904/imageorbs_receipt.png?ex=6b37fcd8&is=6b36ab58&hm=a984db56165be70e30a79988a2da223b46bf6e36ce890e98fbc2351a0a8b357b&format=webp&quality=lossless)

Every Orb Void transfer opens a frosted liquid-glass confirmation receipt showing **Amount to Throw**, **Balance After**, **Total Thrown After**, and **Projected Tier** before sending permanently.

---

## 5. Quests (`MAXIMIZER`)

> For safety comparisons vs DevTools scripts and full task type details, see the dedicated **[Quests Guide](quests.md)**.

![Discord Badge Studio Quests](https://media.discordapp.net/attachments/1403540020736032790/1588282427946569749/image.png?ex=6b3802c7&is=6b36b147&hm=95ab3f1764cc23d1cc7bcdb5ef1504ec21999d7623c70e5a61e9f49d98794590&format=webp&quality=lossless)

- **All Quests / Active / Claimed Quests** tabs with real Discord hero artwork, logos, verified publisher badge, and expiry date (`Ends MM/DD`). Claimed quests appear cleanly at the bottom of **All Quests** with their claim date.
- **Nitro 1.2x (+20%) Bonus:** Automatically detects full Discord Nitro (`premium_type == 2`, not Basic/Classic) and shows boosted totals (`840` instead of `700`, `240` instead of `200`) with a **`1.2x`** pill.
- **Safe Finisher Modes:** real-client **Desktop Stand-Ins** for `PLAY_ON_DESKTOP`, **jittered real-time pacing** (`5.2s-7.8s`) for `WATCH_VIDEO`, `20s` heartbeats for `PLAY_ACTIVITY`, clear **Guide** instructions for `STREAM_ON_DESKTOP` and `ACHIEVEMENT_IN_ACTIVITY`, and **in-app hCaptcha popup** if Discord challenges accept/claim.

---

## 6. Official Discord-Style Sign In Flow

Accessible from both the **top-right Login Pill** and **Configuration -> Connected Discord Accounts**, this modal mints a **dedicated session token** directly via `/api/v9/auth/login` so Discord does not log out your Chrome/Opera browser or throw `HTTP 401` / `Gateway 4004`.

### Login Screen (Main / Alt Selector)
![Login Modal Blank UI](https://media.discordapp.net/attachments/1403540020736032790/1588283298306592808/image.png?ex=6b380397&is=6b36b217&hm=b584b8b3f261ffef184ff2f16a48b16c6df65eb3519e5f2e4a44d9ef88fe28c3&format=webp&quality=lossless&width=1280&height=771)

- Choose **Main** or **Alt** at the top right, enter your Email/Phone and Password (with show/hide eye toggle), and click **Log In**. Your password is **never stored**.

### Two-Factor Authentication (2FA / TOTP)
![Login Modal 2FA Step](https://media.discordapp.net/attachments/1403540020736032790/1588283298613039204/image.png?ex=6b380397&is=6b36b217&hm=dd6c562c759c41d9c3abd41408b3276c90644c47b3c233dcb99937bd8fa5ca65&format=webp&quality=lossless)

- If your account has authenticator-app 2FA enabled, the modal smoothly transitions to the auto-focused 6-digit code input.

### Email Verification (New Login Location)
![Login Modal Email Verification](https://media.discordapp.net/attachments/1403540020736032790/1588283298939928737/image.png?ex=6b380397&is=6b36b217&hm=0faa08938dd3e4335d4f0ec66e54990ff03dd4243284df00dc85266863460b12&format=webp&quality=lossless)

- If your account does not have 2FA enabled and Discord sends a **"New login location detected"** email, the modal displays a clean **Check Your Email** step. Click the link in your inbox, then click **I Verified, Log In Again**.
- If Discord requests **hCaptcha**, a visible popup window (`/captcha-widget`) opens automatically and retries login as soon as you solve it.

---

## 7. Configuration (`MAXIMIZER`)

### Connected Accounts, Preferences & Discord Privacy Settings
![Configuration Top](https://media.discordapp.net/attachments/1403540020736032790/1588287185587544177/image.png?ex=6b380735&is=6b36b5b5&hm=ec746a1e8b06621d4ab91e65b9eda61c37c7ffd4cca46d7e328b45ebbe513ce4&format=webp&quality=lossless&width=1536&height=810)

- **Connected Discord Accounts:** displays both **Main (`MAIN`)** and **Alt Viewer (`ALT`)** cards with avatar, display name, `@username`, **Replace / Log In / Add Alt**, and **Log Out** icon buttons using the exact same Discord-style login popup.
- **App Preferences:** toggle **Mask Tokens in Console** and **Auto-Fetch Base Cookies**.
- **Discord Settings (Data & Privacy):** live `/users/@me/consent` toggles for **Use data to improve Discord** and **Use data to personalize my Discord experience** (auto-enabled before Game Time, Game Variety, and Go Live start).

### Session Credentials (`session.json`)
![Configuration Session Credentials](https://media.discordapp.net/attachments/1403540020736032790/1588287637909807104/image.png?ex=6b3807a1&is=6b36b621&hm=1965cd0783237ad533e12297d5870dce738187d912dfa50246e43232266f0518&format=webp&quality=lossless&width=1536&height=828)

> [!TIP]
> **Everything Can Be Generated Inside the App:**
> You do **not** need to manually extract cookies, analytics tokens, or fingerprints in DevTools. Just complete a **real-time sign-in** using the in-app Discord Login modal, and the app automatically fetches/generates every supporting credential (`cookie` base cookies, `analytics_token`, `fingerprint`, and token metadata) inside `session.json`.

Manual editing, **View/Hide**, **Validate**, **Auto-Fetch Base**, **Refresh Live**, per-field **Reset**, and confirmed **Reset All Values** remain available for advanced users.

---

## 8. Badge Studio (`PROFILE & BADGES`)

![Badge Studio Library](https://media.discordapp.net/attachments/1403540020736032790/1588288418541211678/image.png?ex=6b38085b&is=6b36b6db&hm=4484df5e724d1bd85a52335c6f6bb00e58697477ca61899bdc5c5f93197b72c6&format=webp&quality=lossless&width=1536&height=820)

- Complete Discord badge library with animated emerald loading splash, live account sync banner, glowing metric pedestals (`Badges Availed`, `Tiers Unlocked`, `Claimable Unlocked`), category rail, status filters, List/Grid toggle, sticky Detail Inspector, tier roadmaps, rarity estimates, and claim guides.
- Now includes **Orb Void** (`badge_id: 23`, all 10 tiers **Eclipse** -> **Quasar**) synced live with your account and linked straight to the **Orb Void** page.
- Groups the three mutually exclusive **HypeSquad Houses** as 1 combined claimable slot.

---

## 9. HypeSquad (`PROFILE & BADGES`)

![HypeSquad Houses View](https://media.discordapp.net/attachments/1403540020736032790/1588288963985014905/image.png?ex=6b3808dd&is=6b36b75d&hm=c5cbc5823cbc2a9b4161ef8a953ffade530bc65c4b8f7837c20cd57c835f16e2&format=webp&quality=lossless&width=1536&height=812)

- Displays **House of Bravery**, **House of Brilliance**, and **House of Balance** with live current-house sync and **Leave House** action.
- *Important:* See **[HypeSquad Issue (`HTTP 405`)](hypesquad-issue.md)** before clicking **Leave House**, as Discord currently blocks rejoining/switching via `POST /api/v9/hypesquad/online`.

---

## 10. Live Console, Profile & Support

- **Live Console (`MAXIMIZER`):** unified SSE logs across Games, Voice v8, DAVE MLS, Alt Watcher, Orb Void, Quests, Science, Rate Guard, and Profile with search, filters, copy, `.log` export, and clear.
- **Profile (`PROFILE & BADGES`):** inspect your own or any Discord User ID's avatar, banner, legacy username, mutuals, equipped badges, and tier progress bars.
- **Support & Hosting (`SUPPORT`):** minimal overview of 24/7 Cloud Hosting, Custom Plans, Web Control Panel, ticket rules, and official Discord & GitHub links.

---

<div align="center">

[Back to Documentation Home](README.md) · [Orb Void Guide](orb-void.md) · [Quests Guide](quests.md) · [Troubleshooting](troubleshooting.md)

</div>
