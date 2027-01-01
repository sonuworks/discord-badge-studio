<div align="center">

# Orb Void Guide

**Live Discord Orbs Balance, Cosmic Void Badge Tracker & Permanent Sink Control**

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Docs-Home-10b981?style=flat-square" alt="Docs Home" /></a>
  <a href="quests.md"><img src="https://img.shields.io/badge/Earn%20Orbs-Quests%20Guide-5865F2?style=flat-square" alt="Quests Guide" /></a>
  <a href="desktop-app.md"><img src="https://img.shields.io/badge/Desktop-App%20Guide-22c55e?style=flat-square" alt="Desktop App Guide" /></a>
  <img src="https://img.shields.io/badge/Badge%20ID-23-8b5cf6?style=flat-square" alt="Badge ID 23" />
</p>

</div>

---

> [!WARNING]
> **Select Account Rollout Only:** The **Orb Void** badge and sink endpoint (`/api/v9/users/@me/virtual-currency/orb-void`) are currently being rolled out by Discord **only to select accounts**. If your account does not have access yet, Discord returns **`HTTP 403`** or **`HTTP 404`**, and the app will display a **ROLLOUT GATED** status pill instead of sending any Orbs.

> [!CAUTION]
> **Permanent & Irreversible Transfers:** Every Orb thrown into the Void is **permanently consumed** on your Discord account and cannot be refunded or recovered. Always review the confirmation receipt modal before pressing **Confirm & Send**.

---

## Orb Void Overview

![Orb Void Main View](https://media.discordapp.net/attachments/1403540020736032790/1588275396548497568/image.png?ex=6b37fc3b&is=6b36aabb&hm=9b4877c2efe10e21ec5e338623a97d3b5e7f393013e846f1e5687d412f4e2a88&format=webp&quality=lossless&width=1536&height=818)

Located under **`MAXIMIZER -> Orb Void`** in the sidebar, this studio lets you:

- Monitor your live **Discord Orb Balance** (`GET /api/v9/users/@me/virtual-currency/balance`) with the official Discord Orbs emblem.
- Track your live **Orbs Thrown** count and current tier directly from **`GET /api/v9/users/@me/badges` (`badge_id: 23`)**.
- Preview tier progression across all **10 cosmic tiers** in real time before throwing a single Orb.
- Dispatch controlled transfers to the official Void sink (`POST /api/v9/users/@me/virtual-currency/orb-void`) using a frosted **Confirmation Receipt** modal.
- View your **Endpoint Diagnostics** (`Balance API`, `Badges API`, profile visibility, copyable `sink_id`) and **Session Activity** log.

---

## Top Hero Void Badge Track

The top tracker shows your exact tier progress **out of 10** using an animated **liquid green** progress bar:

- Reaching **Tier 5 (Protostar)** displays **`50%`**.
- Typing an Orb quantity into the throw box dynamically displays a translucent **preview fill** for any new tier(s) you would unlock.
- Clicking any of the **10 compact tier chips** (`1` to `500K`) prefills the exact number of Orbs required to reach that milestone.

---

## All 10 Official Void Badge Tiers

All 10 official SVG emblems live in `assets/orb-void/` and are also synced live inside **Badge Studio** (`Progression & Activity -> Orb Void`).

| Tier | Badge Name | Orbs Thrown Required | Accent Colors | Asset File |
| :---: | :--- | :---: | :--- | :--- |
| **1** | **Eclipse** | `1` | `#809aa8` | `assets/orb-void/eclipse.svg` |
| **2** | **Meteorite** | `500` | `#5e93ac` | `assets/orb-void/meteorite.svg` |
| **3** | **Comet** | `1,000` | `#2e82a8` | `assets/orb-void/comet.svg` |
| **4** | **Aurora** | `5,000` | `#0886dc` | `assets/orb-void/aurora.svg` |
| **5** | **Protostar** | `10,000` | `#10c0af` | `assets/orb-void/protostar.svg` |
| **6** | **Supergiant** | `30,000` | `#42b534` | `assets/orb-void/supergiant.svg` |
| **7** | **Nebula** | `100,000` | `#926ef5` -> `#3fbe39` | `assets/orb-void/nebula.svg` |
| **8** | **Magnetar** | `200,000` | `#f225fe` -> `#4e3ffd` | `assets/orb-void/magnetar.svg` |
| **9** | **Supernova** | `350,000` | `#fc378e` -> `#2c9bac` -> `#821fc3` | `assets/orb-void/supernova.svg` |
| **10** | **Quasar** | `500,000` | `#fd7022` -> `#feb702` -> `#fc08d5` | `assets/orb-void/quasar.svg` |

---

## Understanding "To Throw" vs "To Earn"

A common question when earning more Orbs from Quests:

> *"Why did my **Best Reachable** card change, while the **Throw Orbs into the Void** caption stayed at `19,999`?"*

Both numbers are accurate and measure different things:

| Metric | Formula | When It Changes |
| :--- | :--- | :--- |
| **More to throw** | `next_threshold - orbs_thrown` | Drops **only after you throw Orbs** into the Void |
| **More to earn** (`Best Reachable` card) | `next_threshold - (orbs_thrown + orb_balance)` | Drops **immediately when you earn Orbs** from Quests |

In the app caption, both are shown clearly side by side, for example:
`19,999 more to throw (13,520 more to earn) for Supergiant.`

---

## Throwing Orbs & Confirmation Receipt

![Orb Void Confirmation Receipt](https://media.discordapp.net/attachments/1403540020736032790/1588276057407094904/imageorbs_receipt.png?ex=6b37fcd8&is=6b36ab58&hm=a984db56165be70e30a79988a2da223b46bf6e36ce890e98fbc2351a0a8b357b&format=webp&quality=lossless)

1. Use the preset chips (**`+1`**, **`+500`**, **`+1,000`**, **`+5,000`**, **`NEXT TIER`**, **`MAX BALANCE`**), enter a custom positive integer, or click any locked tier card to prefill its exact milestone amount.
2. Check the live **Outcome Preview Strip** (`Balance After`, `Total Thrown`, `Projected Tier`).
3. Click **THROW ORBS** to open the **Confirm Orb Void Transfer** receipt modal.
4. Review all four summary rows and click **Confirm & Send**.
5. Both your **Orb Balance** and **Void Badge Progress** automatically re-sync from Discord immediately after a successful transfer.

---

## Local API & Discord Endpoints

| Local Route | Method | Upstream Discord Endpoint | Purpose |
| :--- | :---: | :--- | :--- |
| `/api/orb-void/status?force=0\|1&scope=all\|balance\|badge` | `GET` | `GET /api/v9/users/@me/virtual-currency/balance` + `GET /api/v9/users/@me/badges` | Fetch live balance, thrown count (ID `23`), tier progression, and session history |
| `/api/orb-void/throw` | `POST` | `POST /api/v9/users/@me/virtual-currency/orb-void` | Validates `confirm: true`, quantity, and balance before dispatching with `sink_id` and `batch_timestamp` |

Current Void sink payload:
```json
{
  "sink_id": "1586948886608478208",
  "quantity": 500,
  "batch_timestamp": "2026-12-31T16:50:00.000Z"
}
```

---

## Troubleshooting Orb Void

| Status / Symptom | Meaning | What To Do |
| :--- | :--- | :--- |
| **`HTTP 403` / `HTTP 404` (`ROLLOUT GATED`)** | Your account is not in Discord's Orb Void rollout yet | Wait for Discord to enable Orb Void on your account. No workaround exists on the client side. |
| **`HTTP 400`** | `ORB_VOID_SINK_ID` may have changed or expired | Check for an app update or report the error message in the Support Server. |
| **`HTTP 401` (`TOKEN INVALID`)** | Saved session token expired or was revoked | Open the top-right Login Pill or **Configuration** and sign in again. |
| **`HTTP 429`** | Rate limited by Discord | Wait for the `retry_after` cooldown shown in the toast and session log. |
| **Badge shows "Hidden"** | The Void badge is hidden on your Discord profile | Toggle badge visibility inside Discord User Settings -> Profiles. |

---

<div align="center">

[Back to Documentation Home](README.md) · [Quests Guide](quests.md) · [Desktop App Guide](desktop-app.md)

</div>
