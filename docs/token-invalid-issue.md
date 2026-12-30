<div align="center">

# Token Invalidation & Browser Logout Issue

**Effective December 2026: Understanding `HTTP 401` / `Gateway 4004` / Immediate Browser Logouts**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="troubleshooting.md"><img src="https://img.shields.io/badge/Prev-Troubleshooting-f59e0b?style=flat-square" alt="Prev: Troubleshooting" /></a>
  <a href="hypesquad-issue.md"><img src="https://img.shields.io/badge/Related-HypeSquad%20Issue-8b5cf6?style=flat-square" alt="HypeSquad Issue" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Solved%20via%20Tool%20Login-22c55e?style=for-the-badge" alt="Solved via Tool Login" />
  <img src="https://img.shields.io/badge/Effective-December%202026-f59e0b?style=for-the-badge" alt="Effective December 2026" />
  <img src="https://img.shields.io/badge/Recommended%20Fix-Email%20%2B%20Password%20%2B%202FA-10b981?style=for-the-badge" alt="Recommended Fix" />
</p>

</div>

---

> [!TIP]
> **WORKING SOLUTION (RECOMMENDED):** **Sign in directly inside Discord Badge Studio** (**Configuration -> Sign In with Discord (Dedicated Session)**) using **Email + Password + 2FA** instead of copying a browser token from Chrome/Opera!
>
> Copying a browser token forces your browser and the tool to share the same session with conflicting TLS/headers, which triggers Discord's December 2026 revocation loop. Logging in directly via the tool calls `POST /api/v9/auth/login` to mint a **separate, dedicated session token** just for the app, so your browser stays logged in and the token works smoothly.

> [!NOTE]
> **Background:** Starting in **December 2026**, Discord tightened server-side session-integrity enforcement across selected accounts. Using a copied browser token in an external script may immediately revoke that token and log out your browser (`HTTP 401` / `Gateway 4004`). Direct **in-app login** solves this completely by creating an independent session.

---

## Exact Symptoms You Will See

When an affected account's token is used in any external tool (Discord Badge Studio GUI, terminal `stream.py`, `games.py`, `BadgeMaxxer`, or the original CLI), you will see the following sequence:

```text
[Browser DevTools Console]
[GatewaySocket] [WS CLOSED] (true, 4003, Not authenticated.)
[GatewaySocket] [RESUME] resuming session ..., seq: ...
[GatewaySocket] [INVALID_SESSION]
[GatewaySocket] [WS CLOSED] because of authentication failure, marking as closed.
[GatewaySocket] [RESET] (true, 4004, Authentication failed.)
[Routing/Utils] transitionTo - Transitioning to /login
GET  https://discord.com/api/v9/users/@me/settings-proto/2  401 (Unauthorized)
PATCH https://discord.com/api/v9/users/@me/settings-proto/1 401 (Unauthorized)
GET  https://discord.com/api/v9/users/@me                   401 (Unauthorized)
Body: {"message": "401: Unauthorized", "code": 0}
```

- **Browser:** Immediately shows **`Please log in again.`**
- **Discord Badge Studio (UI):** Displays **`TOKEN INVALID (401)`** / **`TOKEN EXPIRED`** in Configuration, Badge Studio, HypeSquad, and the Dashboard readiness badge.
- **Terminal (`stream.py`):** Immediately closes after connecting with **`code 4004: Authentication failed.`**

---

## Why This Happens (Effective December 2026)

```mermaid
flowchart TD
    Token["User copies session token<br/>from Browser"] --> Script["External tool sends REST /<br/>Gateway request with token"]
    Script --> Edge["Discord Edge &<br/>Session-Integrity Engine"]
    Edge --> Check{"Account in stricter<br/>enforcement bucket?"}
    Check -->|"No (unaffected account)"| OK["Works normally<br/>(HTTP 200 / 204)"]
    Check -->|"Yes (affected account)"| Revoke["Immediate server-side revoke"]
    Revoke --> B1["Browser: 4003 -> INVALID_SESSION -> 4004 -> /login"]
    Revoke --> B2["REST API: HTTP 401 Unauthorized"]
    Revoke --> B3["Gateway: Close Code 4004"]
```

Discord correlates multiple signals on the server side when checking whether a user session token is still legitimate:

| Signal | What Discord Compares |
| :--- | :--- |
| **TLS / HTTP2 Fingerprint (`JA3`/`JA4`)** | Python's stdlib TLS stack (`urllib` / raw `ssl`) vs a real Chromium or Electron handshake |
| **Client Metadata** | Browser headers (`Chrome`, `Sec-Ch-Ua`, `X-Installation-Id`) vs desktop headers (`Discord Client`, `Electron`) |
| **Dual-Client Usage** | Same session token actively connected from a browser and an external script simultaneously |
| **Account Rollout Bucket** | Progressive A/B-style rollout across account snowflakes and trust history (explains why one account can work while others fail immediately) |

---

## Everything We Already Tested & Ruled Out

| Suspected Cause | Verified Result |
| :--- | :--- |
| **Bug in Discord Badge Studio** | Ruled out. Fails identically in terminal `stream.py`, `BadgeMaxxer`, and the original CLI (`sonuworks/discord-badge-maximizer`). |
| **Malformed `X-Super-Properties` or `User-Agent`** | Ruled out. All modules share consistent UUIDv4-backed properties decoded live from `cordapi.dolfi.es` and paired with matching `User-Agent` via `_ua_from_super_props()`. |
| **Token formatting / truncation** | Ruled out. Verified 3-part dot format, zero whitespace, valid numeric snowflake ID. |
| **Browser extensions** | Ruled out. Fails identically in a clean, zero-extension browser profile. |
| **Corrupted browser cache / storage** | Ruled out. Fails after clearing all site data for `discord.com`. |
| **Stale account-bound fingerprint** | Fixed in code (`write_session()` clears `fingerprint` when `token` changes), yet affected accounts still fail server-side. |
| **OAuth2 (`Bearer`) alternative** | Not possible. Discord restricts `/science`, Voice/Go Live Gateway, `/@me/badges`, `/@me/consent`, and `/hypesquad/online` to first-party user tokens. |
| **Browser switching (Chrome / Opera / Edge / Firefox)** | Does not resolve it. Every browser produces a browser session token that gets revoked once used outside the browser on flagged accounts. |

---

## The Fix: Sign In Directly Through the Tool

1. Open **Configuration** inside Discord Badge Studio.
2. Find **SIGN IN WITH DISCORD (DEDICATED SESSION)** above the Session Credentials card.
3. Choose **Main Discord Token** (or **Alt Viewer Token** for your streaming watcher).
4. Enter your **Email** and **Password** and click **SIGN IN**. *(Your password is never stored.)*
5. Complete the step Discord asks for (if any):
   - **New login location email (no 2FA):** Open your email, click Discord's **Verify Login** link, then come back and click **SIGN IN** again.
   - **Captcha:** Click **OPEN CAPTCHA WINDOW**, solve the hCaptcha directly in the popup window, and the app automatically finishes signing in.
   - **2FA (Authenticator app):** Enter your 6-digit code in the inline box and click **VERIFY 2FA**.
6. Your fresh, dedicated session token is saved directly to `session.json` and your browser remains completely unaffected.

---

## Additional Retries (If You Still Use a Manual Token)

There is **no guarantee** these will unlock an affected account, because enforcement happens on Discord's backend. However, these clean retries are safe to test once:

| Step | What To Try | Why |
| :---: | :--- | :--- |
| **1** | **Log out all devices & reset session once** | Sign into one official client -> **User Settings -> Devices -> Log Out All Known Devices** -> change password -> confirm 2FA is ON. Clears stale/flagged sessions. |
| **2** | **Wait 24 to 72 hours (cool down)** | Leave the affected account strictly on one official client with zero script/token usage so automated risk checks can settle. |
| **3** | **Clear stuck browser site data** | If a browser loops on `Please log in again`, open DevTools (`F12`) -> **Application -> Storage -> Clear site data** for `discord.com`, then sign back in once. |
| **4** | **Verify no IP / VPN flapping** | Avoid switching VPNs or locations mid-session while logged into Discord. |
| **5** | **Do a clean single-account test** | In Configuration, run **Reset All Values** (`RESET`), then enter only the single account token you want to test so no old cookies or fields linger. |

---

## If It Still Doesn't Work

> [!IMPORTANT]
> **Honest Conclusion:** If an account still gets `4003 -> INVALID_SESSION -> 4004 -> 401` after trying the clean retries above, **there is nothing we can do on the tool side, and there is no reliable fix available right now.** This is Discord's own server-side security decision.

**What to do instead on affected accounts:**
- **Stop pasting that account's token into external scripts.** Repeated invalidations can escalate into temporary locks or account standing violations.
- **Use Desktop Stand-Ins for Game Time:** Stand-Ins mode launches harmless local executables while your **official Discord Desktop app** stays logged in normally. It **never** sends or touches your user token, so it works even on affected accounts.
- **Keep affected accounts on official clients** for day-to-day use until Discord changes its behavior or a safe official path exists.

---

<div align="center">

**Related:** [HypeSquad HTTP 405 Issue](hypesquad-issue.md) | [Troubleshooting](troubleshooting.md) | [Docs Hub](README.md)

</div>
