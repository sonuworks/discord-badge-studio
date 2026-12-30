<div align="center">

# HypeSquad Houses API Issue (`HTTP 405`)

**Effective December 2026: Discord Disabled Joining & Switching HypeSquad Houses via API**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Hub-1f2937?style=flat-square" alt="Docs Hub" /></a>
  <a href="troubleshooting.md"><img src="https://img.shields.io/badge/Prev-Troubleshooting-f59e0b?style=flat-square" alt="Prev: Troubleshooting" /></a>
  <a href="token-invalid-issue.md"><img src="https://img.shields.io/badge/Related-Token%20Invalid%20Issue-ef4444?style=flat-square" alt="Token Invalid Issue" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Status-Patched%20by%20Discord-ef4444?style=for-the-badge" alt="Patched by Discord" />
  <img src="https://img.shields.io/badge/POST%20%2F%20PUT-HTTP%20405-f59e0b?style=for-the-badge" alt="HTTP 405" />
  <img src="https://img.shields.io/badge/DELETE%20(Leave)-Still%20Active-22c55e?style=for-the-badge" alt="DELETE Still Active" />
</p>

</div>

---

> [!WARNING]
> **Summary:** Previously, even after Discord removed the in-app HypeSquad quiz, users could still join or switch between **Bravery**, **Brilliance**, and **Balance** using the unofficial endpoint `POST /api/v9/hypesquad/online`. As of **December 2026**, Discord disabled `POST` and `PUT` on that endpoint completely, returning **`HTTP 405 Method Not Allowed`** at the API edge.

---

## Exact Error You Will See

When clicking **Join Bravery & Claim**, **Join Brilliance & Claim**, or **Join Balance & Claim** inside the **HypeSquad** tab:

```text
HTTP/1.1 405 Method Not Allowed
{"message": "405: Method Not Allowed", "code": 0}
```

Discord Badge Studio now translates this cleanly into a readable message:

> `Discord has disabled joining or switching HypeSquad Houses (POST /api/v9/hypesquad/online returns HTTP 405 Method Not Allowed). You can still remove an existing house using Leave House.`

---

## Live Endpoint Status Matrix

Verified directly against `https://discord.com/api/v9/hypesquad/online` (unauthenticated probe):

| HTTP Method | Action | Discord Response | Current Status |
| :---: | :--- | :---: | :--- |
| **`POST`** | Join or switch HypeSquad House (`{"house_id": 1\|2\|3}`) | `405 Method Not Allowed` | **Disabled by Discord** |
| **`PUT`** | Alternate write attempt | `405 Method Not Allowed` | **Disabled by Discord** |
| **`DELETE`** | Leave current HypeSquad House (remove badge) | `401 Unauthorized` (unauthenticated) | **Still active** (requires valid token) |

> [!NOTE]
> Because `POST` and `PUT` return `405 Method Not Allowed` **before** authentication is even checked, this is a global route-level patch on Discord's servers. Browser console scripts, cURL commands, and third-party tools all fail identically.

---

## What Changed Over Time

```mermaid
flowchart LR
    A["Earlier:<br/>Official in-app quiz<br/>available in Discord"] --> B["Stage 2:<br/>Quiz removed from UI;<br/>POST /hypesquad/online<br/>still worked unofficially"]
    B --> C["December 2026:<br/>POST & PUT return<br/>HTTP 405 Method Not Allowed;<br/>only DELETE remains active"]
```

---

## What Still Works Inside Discord Badge Studio

| Feature | Status | Notes |
| :--- | :---: | :--- |
| **Inspecting Your Current House** | **Works** | Syncs live from your Discord profile badges and highlights your active house as **CURRENT HOUSE**. |
| **Browsing House Descriptions & Emblems** | **Works** | Shows House of Bravery (`01`), House of Brilliance (`02`), and House of Balance (`03`). |
| **Leaving an Existing House (`DELETE`)** | **Still active** | Removes your HypeSquad badge from your profile. **Do not click this if you want to keep your badge**, because you cannot currently rejoin! |
| **Badge Studio 1-Slot Claimable Tracking** | **Works** | All 3 houses are grouped as **1 mutually exclusive slot**. If you already own one house, the other two show **Switchable** instead of **Still Claimable**. |
| **Joining or Switching Houses (`POST`)** | **Blocked by Discord** | Returns `HTTP 405 Method Not Allowed` globally. |

> [!CAUTION]
> **If you already have a HypeSquad House badge, DO NOT click `Leave House` unless you are sure you want to lose it.** Because Discord currently blocks `POST /api/v9/hypesquad/online`, there is **no way to rejoin or get the badge back** if you leave!

---

## Is There Any Fix or Workaround?

**No.** There is currently no working API method, console script, or tool that can join or switch HypeSquad Houses once Discord disabled `POST` and `PUT` on `/api/v9/hypesquad/online`.

- We keep the **HypeSquad** page in Discord Badge Studio so you can still inspect the three houses, view your synced membership status, and stay ready in case Discord ever re-enables the endpoint in the future.
- If you see a tool or script online claiming to bypass this `405` error right now, be cautious: it may be outdated or attempting to steal your token.

---

<div align="center">

**Related:** [Token Invalid Issue (`401` / `4004`)](token-invalid-issue.md) | [Troubleshooting](troubleshooting.md) | [Docs Hub](README.md)

</div>
