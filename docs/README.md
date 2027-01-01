<div align="center">

# Discord Badge Studio Documentation

**Complete guide, technical reference, use cases, troubleshooting, and FAQ**

<p align="center">
  <a href="getting-started.md"><img src="https://img.shields.io/badge/1-Getting%20Started-22c55e?style=for-the-badge" alt="Getting Started" /></a>
  <a href="desktop-app.md"><img src="https://img.shields.io/badge/2-Desktop%20App-10b981?style=for-the-badge" alt="Desktop App" /></a>
  <a href="terminal-mode.md"><img src="https://img.shields.io/badge/3-Terminal%20Mode-0ea5e9?style=for-the-badge" alt="Terminal Mode" /></a>
  <a href="architecture.md"><img src="https://img.shields.io/badge/4-Architecture-8b5cf6?style=for-the-badge" alt="Architecture" /></a>
  <a href="troubleshooting.md"><img src="https://img.shields.io/badge/5-Troubleshooting-f59e0b?style=for-the-badge" alt="Troubleshooting" /></a>
  <a href="faq-and-safety.md"><img src="https://img.shields.io/badge/6-FAQ%20%26%20Safety-ef4444?style=for-the-badge" alt="FAQ & Safety" /></a>
</p>

<p align="center">
  <a href="../README.md"><img src="https://img.shields.io/badge/Back%20to-README-1f2937?style=flat-square" alt="Back to README" /></a>
  <a href="https://discord.gg/rRsZZNzaqh"><img src="https://img.shields.io/badge/Discord-Support%20Server-5865F2?style=flat-square&logo=discord&logoColor=white" alt="Discord Support" /></a>
  <a href="https://youtu.be/d7OfBuXf0HQ"><img src="https://img.shields.io/badge/YouTube-Walkthrough-FF0000?style=flat-square&logo=youtube&logoColor=white" alt="YouTube Walkthrough" /></a>
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/License-MIT-success?style=flat-square" alt="MIT License" />
</p>

</div>

---

> [!NOTE]
> Welcome to the official documentation for **Discord Badge Studio**. Whether you are setting up the desktop app for the first time, scheduling daily Game Time runs in Terminal Mode, or diagnosing a tricky Discord API error code, everything is organized here in plain, practical language.

---

## Documentation Map

| Guide | What You Will Find | Best For |
| :--- | :--- | :--- |
| **[Getting Started](getting-started.md)** | Python setup, dependencies, `launch_app.bat` / `main.py` menu, obtaining credentials, privacy toggles, first-run checklist | First-time users |
| **[Desktop App Guide](desktop-app.md)** | Full walkthrough of every sidebar section with screenshots: Dashboard, Streaming Studio, Games Studio, Orb Void, Quests, Live Console, Configuration, Profile, Badge Studio, HypeSquad, Support | Visual GUI users |
| **[Orb Void Guide](orb-void.md)** | Live Orb balance, all 10 cosmic Void tiers (`Eclipse` -> `Quasar`), select-account rollout warning, `to throw` vs `to earn`, confirmation receipt, API & errors | Orb Void users |
| **[Quests Guide & Completer](quests.md)** | Discord-style Quests hub, Nitro `1.2x` bonus, safer paced video watcher & real-client Stand-Ins, `ACHIEVEMENT_IN_ACTIVITY`, in-app hCaptcha, lifetime badge ID `14` | Quest farmers |
| **[Terminal Mode Guide](terminal-mode.md)** | Standalone CLI usage for `backend/games.py` and `backend/stream.py`, CLI flags, Windows Task Scheduler & Linux cron | Headless / server users |
| **[Architecture & API](architecture.md)** | Mermaid system diagrams, Voice v8 + DAVE MLS sequence flow, Rate Limiter, local HTTP/SSE API endpoint reference | Developers & contributors |
| **[Troubleshooting](troubleshooting.md)** | HTTP & Gateway codes (`401`, `403`, `405`, `429`, `4003`, `4004`), Stand-Ins detection, streaming hours not counting | Fixing issues quickly |
| **[Token Invalid Issue](token-invalid-issue.md)** | Solution for December 2026 token revocations (`4003 -> 4004 -> 401`): **Sign In via Tool (Email + Password + 2FA)**, plus email verification & retries | Affected accounts |
| **[HypeSquad Issue (`405`)](hypesquad-issue.md)** | December 2026 patch disabling `POST`/`PUT /api/v9/hypesquad/online`, live endpoint matrix, and why not to click `Leave House` | HypeSquad users |
| **[FAQ, Use Cases & Safety](faq-and-safety.md)** | Real-world use cases, common questions, OAuth2 limits, security practices, risk comparison charts, publishing checklist | Everyone |

---

## At a Glance: Choosing Your Mode

```mermaid
flowchart LR
    Start["Run launch_app.bat<br/>or python main.py"] --> Choice{"Choose Mode"}
    Choice -->|"1 or ENTER (Default)"| App["Desktop App<br/>Full GUI + Live Sync"]
    Choice -->|"2"| CLI["Terminal Mode<br/>Lightweight CLI"]
    App --> AppFeatures["Dashboard, Streaming Studio,<br/>Games Studio, Badge Studio,<br/>HypeSquad, Profile, Config"]
    CLI --> StreamCLI["Stream Script<br/>python -m backend.stream"]
    CLI --> GameCLI["Game Script<br/>python -m backend.games"]
```

| Capability | Desktop App (`[1]`) | Terminal Mode (`[2]`) |
| :--- | :---: | :---: |
| **Game Time (Desktop Stand-Ins)** | Yes | Yes |
| **Game Time (Daily 24h Endpoint)** | Yes | Yes |
| **Daily OS Auto-Scheduler** | Yes | Yes (`--install` / `--run`) |
| **Game Variety Booster** | Yes | Yes |
| **Go Live Streaming (Voice v8 + DAVE E2EE)** | Yes | Yes |
| **Automated Alt Watcher (`OP 20`)** | Yes | Yes |
| **Rate Limit Guard (`RATE_LIMITER`)** | Yes | Yes |
| **Auto-Enable Data & Privacy Consent** | Yes (Automatic) | Manual (Warns in Console) |
| **Live Badge Studio Library & Rarity Index** | Yes | No |
| **HypeSquad House Inspector** | Yes | No |
| **Unified Dashboard & SSE Live Console** | Yes | No |

---

## Badge Progression Overview

| Badge | How Progress Counts | Tier 1 | Tier 10 (Max) | Recommended Method |
| :--- | :--- | :---: | :---: | :--- |
| **Game Time** | Cumulative hours playing detectable games | 1 hour | 5,000 hours | Desktop Stand-Ins (guaranteed) or Daily 24h Endpoint |
| **Game Variety** | Unique detectable titles launched | 2 games | 100 games | Game Variety Booster (`1h` default per game) |
| **Streaming** | Hours streaming live in VC with 1+ viewer | 1 hour | 5,000 hours | Streaming Studio + Alt Watcher (`OP 20`) |
| **Orb Void** *(select rollout)* | Discord Orbs permanently thrown into the Void | 1 Orb | 500,000 Orbs | Orb Void Studio (`badge_id: 23`) |
| **Quests** | Official Discord Quests completed (`badge_id: 14`) | 1 Quest | Unlimited | Quests Hub (Stand-Ins + Paced Video) |

> [!TIP]
> Discord does not update progression badges instantaneously. After claiming titles or finishing a stream session, expect Discord's analytics warehouse to reflect updated progress within **24 to 48 hours**.

---

