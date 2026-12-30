<div align="center">

# Getting Started

**Installation, launching, credentials, and your first 5 minutes**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="desktop-app.md"><img src="https://img.shields.io/badge/Next-Desktop%20App%20Guide-22c55e?style=flat-square" alt="Next: Desktop App Guide" /></a>
</p>

</div>

---

## System Requirements

| Requirement | Minimum | Notes |
| :--- | :--- | :--- |
| **Python** | 3.10 or newer | Check with `python --version` or `py -3 --version` |
| **OS** | Windows 10/11 (primary), Linux, macOS | Fingerprint generation and `.exe` Stand-Ins are Windows-first; Linux supports native & alternate clients |
| **Browser** | Microsoft Edge or Google Chrome | Used automatically for Desktop App window mode (falls back to default browser) |
| **Python Packages** | `cryptography>=41.0.0`, `dave.py>=1.1.0` | Installed via `pip install -r requirements.txt` |
| **FFmpeg** | Optional | Only required if you want real video playback (`assets/video.mp4`) in Streaming Studio; without it, silent Opus fallback is used |

---

## Step 1: Install Dependencies

Clone or extract the repository, open a terminal inside the project folder, and run:

```bash
python --version
pip install -r requirements.txt
```

> [!TIP]
> On Windows, if you double-click **`launch_app.bat`**, it automatically checks whether `cryptography` and `dave.py` are installed and runs `pip install -r requirements.txt` for you if anything is missing.

---

## Step 2: Launch via `launch_app.bat` or `main.py`

You have two ways to start the launcher:

- **Windows (one click):** Double-click **`launch_app.bat`**.
- **Any OS (terminal):** Run **`python main.py`**.

Both open the interactive emerald-themed mode menu:

```text
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  DISCORD BADGE STUDIO  / Select Mode
  ──────────────────────────────────────────────────────────────

    [1]  App   RECOMMENDED
         Full desktop studio with UI, Badge Library & HypeSquad

    [2]  Terminal
         Run standalone Stream or Game CLI scripts

  ──────────────────────────────────────────────────────────────
  Press ENTER for default (App)
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

- Press **`ENTER`** or type **`1`** to start the **Desktop App** (local HTTP/SSE backend + Edge/Chrome app window).
- Type **`2`** to open the **Terminal Scripts** sub-menu (`[1] Stream Script` or `[2] Game Script`).

> [!NOTE]
> You do **not** need to run a separate backend command. `main.py` starts the backend server automatically in a background thread and shuts it down cleanly (along with active workers) when you close the app window.

---

## Step 3: Obtain Your Credentials

All credentials are stored locally in **`session.json`** and shared between the Desktop App and Terminal Mode.

### A. Sign In via Tool (Recommended: Dedicated Session)

> [!TIP]
> **Best method:** Use the built-in **Email + Password + 2FA** login inside **Configuration** instead of copying a browser token. It mints a **separate session token** via `/api/v9/auth/login`, avoiding browser logouts and `HTTP 401` / `Gateway 4004` errors on affected accounts. Your password is never stored.

1. Open **Configuration -> SIGN IN WITH DISCORD (DEDICATED SESSION)**.
2. Choose **Main Discord Token** (or **Alt Viewer Token**).
3. Enter your **Email** and **Password**, then click **SIGN IN**.
4. If prompted:
   - **New login location email:** Click the **Verify Login** link in your email, then click **SIGN IN** again.
   - **Captcha:** Click **OPEN CAPTCHA WINDOW** and complete the hCaptcha in the visible popup.
   - **2FA (Authenticator app):** Enter your 6-digit code and click **VERIFY 2FA**.
5. The dedicated token is saved directly to `session.json`.

### A2. Alternative: Manual Browser Token Copy

Only use this if your account uses SMS/security-key 2FA or you prefer not to sign in with email and password:

1. Open Discord in your browser at `https://discord.com/channels/@me`.
2. Press **`Ctrl + Shift + I`** (`Cmd + Option + I` on macOS) to open Developer Tools.
3. Click the **Network** tab.
4. Filter by **`science`** or **`messages?limit=10`**. If the list is empty, click any DM or channel.
5. Select an outgoing request, open **Headers** -> **Request Headers**, and copy the value of **`authorization`**.
6. Paste it into **Configuration -> Main Discord Token**, then click **Validate** and **Save**.

> [!WARNING]
> Treat your Discord token like your password. Never paste it into public chat, screenshots, GitHub issues, or videos. Keep **Mask Tokens in Console** turned **ON** at all times.

### B. Cloudflare Cookie (`__dcfduid`, `__sdcfduid`, and optional `cf_clearance`)

- **Base cookies (automatic):** Click **Auto-Fetch Base** in Configuration (or leave **Auto-Fetch Base Cookies** ON). The app automatically fetches fresh `__dcfduid` and `__sdcfduid` cookies from `discord.com/app`. For most networks, base cookies alone are enough for `HTTP 204`.
- **`cf_clearance` (only if you get `HTTP 403`):**
  1. In DevTools, open **Application** (or **Storage** in Firefox) -> **Cookies** -> `https://discord.com`.
  2. Copy the value of **`cf_clearance`**.
  3. Append `; cf_clearance=<value>` to the cookie field in Configuration and click **Save**.
  4. Once saved, **Auto-Fetch Base** automatically preserves your `cf_clearance` on future refreshes.

### C. Alt Viewer Token (Optional, Recommended for Streaming)

Discord requires **at least 1 viewer** in the voice channel for Streaming badge hours to count.
1. Sign into a **secondary (alt) Discord account** in a separate browser or browser profile.
2. Make sure the alt account has joined the same server and can view/join your target voice channel.
3. Copy its `authorization` token using the same Network tab steps above.
4. Paste it into **Configuration -> Alt Viewer Account Token**, click **Validate Alt**, and click **Save**.

### D. Executable Fingerprint (Recommended for Game Claims)

1. Open **Games Studio -> Game Variety Booster & Fingerprint**.
2. Leave the hash field blank and click **Auto-Generate & Save**.
3. The app builds a realistic 32-character BLAKE2s signature derived from a Windows 64-bit PE32+ executable and your account snowflake ID.
4. Whenever you switch to a different Discord token, the app automatically clears the old fingerprint so you can generate a fresh one for the new account.

---

## Step 4: Verify Discord Data & Privacy Toggles

For Game Time, Game Variety, and Streaming progress to register, these **two** Discord settings must be **ON**:

| Discord Setting (`User Settings -> Data & Privacy`) | Internal API Flag | Required? |
| :--- | :--- | :---: |
| **Use data to improve Discord** | `usage_statistics` | **Yes (ON)** |
| **Use data to personalize my Discord experience** | `personalization` | **Yes (ON)** |
| Use my Discord activity to personalize Sponsored Content | N/A | Optional |
| Use third-party data to personalize Sponsored Content | N/A | Optional |

> [!TIP]
> In the **Desktop App**, you can view and toggle both required switches directly inside **Configuration -> Discord Settings (Data & Privacy)**. The app also checks and turns them **ON automatically** right before any Game Time, Game Variety, or Go Live job starts.

---

## First-Run Checklist

- [ ] Python 3.10+ installed and `pip install -r requirements.txt` succeeded
- [ ] App launched via `launch_app.bat` or `python main.py`
- [ ] Main Discord Token validated and saved in **Configuration**
- [ ] Base cookies fetched (and `cf_clearance` added only if you hit `HTTP 403`)
- [ ] Both required Data & Privacy toggles are **ON**
- [ ] Executable fingerprint generated in **Games Studio** (if claiming games)
- [ ] Alt Viewer Token added in **Configuration** (if farming Streaming hours solo)
- [ ] **Mask Tokens in Console** left **ON**

---

<div align="center">

**Next:** [Desktop App Guide](desktop-app.md) | [Terminal Mode Guide](terminal-mode.md)

</div>
