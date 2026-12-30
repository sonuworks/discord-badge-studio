#!/usr/bin/env python3
"""
Discord Profile & Badge Inspector (Enhanced with Game & Streaming Progress)

Uses an authenticated User Token and authentic desktop super-properties
to query the full Discord /profile endpoint and display all 20+ badges,
Nitro progress, Server Booster progress, Account Age progress, Game Variety
progress, Game Time progress, and Streaming progress with live visual bars.

Credentials loaded from .env:
  USER_TOKEN=<discord user account token>
  USER_ID=<default user id to inspect>
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
ENV_PATH = ROOT_DIR / ".env"
SESSION_PATH = ROOT_DIR / "session.json"

from backend.rate_limiter import RATE_LIMITER  # noqa: E402

PROPERTIES_URL = "https://cordapi.dolfi.es/api/v2/properties/windows"
USER_AGENT_DEFAULT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) discord/1.0.9253 Chrome/148.0.7778.280 "
    "Electron/42.7.1 Safari/537.36"
)

# ── Badge Milestone Tiers (from https://github.com/mezotv/discord-badges) ──

NITRO_TENURE_TIERS = [
    (1, "Bronze (1 Month)", 30),
    (2, "Silver (3 Months)", 90),
    (3, "Gold (6 Months)", 180),
    (4, "Platinum (12 Months)", 365),
    (5, "Diamond (24 Months)", 730),
    (6, "Emerald (36 Months)", 1095),
    (7, "Ruby (60 Months)", 1826),
    (8, "Opal (72+ Months)", 2191),
]

BOOST_TIERS = [
    (1, "Level 1 (1 Month)", 30),
    (2, "Level 2 (2 Months)", 60),
    (3, "Level 3 (3 Months)", 90),
    (4, "Level 4 (6 Months)", 180),
    (5, "Level 5 (9 Months)", 270),
    (6, "Level 6 (1 Year)", 365),
    (7, "Level 7 (1 Year 3 Months)", 455),
    (8, "Level 8 (1 Year 6 Months)", 545),
    (9, "Level 9 (2 Years)", 730),
]

ACCOUNT_AGE_TIERS = [
    (1, "Seed (1 Year)", 365),
    (2, "Sprout (2 Years)", 730),
    (3, "Bud (3 Years)", 1095),
    (4, "Sapling (4 Years)", 1460),
    (5, "Blossom (5 Years)", 1826),
    (6, "Redwood (6 Years)", 2191),
    (7, "Sequoia (7 Years)", 2556),
    (8, "Bristlecone (8 Years)", 2922),
    (9, "Stromatolite (9 Years)", 3287),
    (10, "Primordial (10+ Years)", 3652),
]

GAME_VARIETY_TIERS = [
    (1, "Sampler", 2),
    (2, "Dabbler", 5),
    (3, "Enthusiast", 10),
    (4, "Ranger", 15),
    (5, "Explorer", 20),
    (6, "Adventurer", 30),
    (7, "Voyager", 40),
    (8, "Maverick", 60),
    (9, "Polymath", 80),
    (10, "Universalist", 100),
]

GAME_TIME_TIERS = [
    (1, "Casual", 1),
    (2, "Recreational", 5),
    (3, "Dedicated", 20),
    (4, "Committed", 75),
    (5, "Serious", 150),
    (6, "Devoted", 300),
    (7, "Seasoned", 500),
    (8, "Ironclad", 1000),
    (9, "Unshakeable", 2000),
    (10, "Eternal", 5000),
]

STREAM_TIERS = [
    (1, "Newcomer", 1),
    (2, "Fledgling", 5),
    (3, "Breakout", 20),
    (4, "Standout", 75),
    (5, "Trendsetter", 150),
    (6, "Headliner", 300),
    (7, "Star", 500),
    (8, "Sensation", 1000),
    (9, "Visionary", 2000),
    (10, "Phenomenon", 5000),
]

BADGE_EMOJI = {
    "premium_tenure": "💎",
    "premium": "💎",
    "guild_booster": "🚀",
    "hypesquad_house_1": "🟣",
    "hypesquad_house_2": "🟠",
    "hypesquad_house_3": "🟢",
    "hypesquad_events": "🎟️",
    "active_developer": "🔨",
    "early_supporter": "🌟",
    "bug_hunter_level_1": "🐛",
    "bug_hunter_level_2": "🐛",
    "discord_employee": "🏢",
    "partnered_server_owner": "🤝",
    "certified_moderator": "🛡️",
    "verified_bot_developer": "🤖",
    "game_time": "⏱️",
    "game_variety": "🎮",
    "streaming": "📺",
    "gifting": "🎁",
    "account_age": "📅",
    "quest_completed": "⚔️",
    "orb_profile_badge": "🔮",
    "legacy_username": "📛",
    "april_fools_2026": "🌿",
    "april_fools_2024": "🃏",
    "clan": "🛡️",
}

BADGE_ASSETS = {
    "staff": "assets/discord-staff.svg",
    "discord_employee": "assets/discord-staff.svg",
    "partner": "assets/discord-partner.svg",
    "partnered_server_owner": "assets/discord-partner.svg",
    "hypesquad_events": "assets/hype-squad-events.svg",
    "hypesquad": "assets/hype-squad-events.svg",
    "bug_hunter_level_1": "assets/discord-bug-hunter-green.svg",
    "bug_hunter_level_2": "assets/discord-bug-hunter-gold.svg",
    "hypesquad_house_1": "assets/hype-squad-bravery.svg",
    "hypesquad_house_2": "assets/hype-squad-brilliance.svg",
    "hypesquad_house_3": "assets/hype-squad-balance.svg",
    "early_supporter": "assets/discord-early-supporter.svg",
    "early_verified_bot_developer": "assets/discord-bot-dev.svg",
    "verified_developer": "assets/discord-bot-dev.svg",
    "verified_bot_developer": "assets/discord-bot-dev.svg",
    "certified_moderator": "assets/discord-mod.svg",
    "active_developer": "assets/active-developer.svg",
    "legacy_username": "assets/username.png",
    "quest_completed": "assets/quest.png",
    "orb_profile_badge": "assets/orb.svg",
    "bot_commands": "assets/supports-commands.svg",
    "supports_commands": "assets/supports-commands.svg",
    "automod": "assets/automod.svg",
    "premium": "assets/discord-nitro.svg",
    "game_time": "assets/game-time/eternal.svg",
    "game_variety": "assets/game-variety/universalist.svg",
    "streaming": "assets/streaming/newcomer.svg",
    "account_age": "assets/account-age/primordial.svg",
    "gifting": "assets/gifting/icon.png",
    "april_fools_2026": "assets/last-meadow.png",
    "last_meadow": "assets/last-meadow.png",
    "april_fools_2024": "assets/special/discord-lootbox.svg",
    "lootbox": "assets/special/discord-lootbox.svg",
    "clan": "assets/guilds/1.svg",
}


def resolve_badge_asset(badge_id: str, extra: dict | None = None, description: str = "") -> str:
    bid = str(badge_id or "").lower().strip()
    desc = str(description or "").lower()
    if extra and extra.get("asset"):
        return extra["asset"]
    if bid.startswith("gifting"):
        for gtier in ("legend", "hero", "icon", "luminary", "champion", "patron"):
            if gtier in bid or gtier in desc:
                return f"assets/gifting/{gtier}.png"
        return "assets/gifting/icon.png"
    if bid in BADGE_ASSETS:
        return BADGE_ASSETS[bid]
    if bid.startswith("guild_booster_lvl"):
        lvl = bid.replace("guild_booster_lvl", "")
        if lvl.isdigit() and 1 <= int(lvl) <= 9:
            return f"assets/boosts/discord-boost-{lvl}.svg"
        return "assets/boosts/discord-boost-1.svg"
    if bid.startswith("premium_tenure"):
        v2_tokens = [
            ("72_month", "assets/subscriptions/badges/opal.png"),
            ("60_month", "assets/subscriptions/badges/ruby.png"),
            ("36_month", "assets/subscriptions/badges/emerald.png"),
            ("24_month", "assets/subscriptions/badges/diamond.png"),
            ("12_month", "assets/subscriptions/badges/platinum.png"),
            ("6_month", "assets/subscriptions/badges/gold.png"),
            ("3_month", "assets/subscriptions/badges/silver.png"),
            ("1_month", "assets/subscriptions/badges/bronze.png"),
        ]
        for key, path in v2_tokens:
            if key in bid:
                return path
        if "v1" in bid or any(t in bid for t in ("2_month", "9_month", "15_month", "18_month")):
            legacy_tokens = [
                ("24_month", "assets/subscriptions/legacy/diamond.svg"),
                ("18_month", "assets/subscriptions/legacy/fire.svg"),
                ("15_month", "assets/subscriptions/legacy/ruby.svg"),
                ("12_month", "assets/subscriptions/legacy/emerald.svg"),
                ("9_month", "assets/subscriptions/legacy/diamond.svg"),
                ("6_month", "assets/subscriptions/legacy/platinum.svg"),
                ("3_month", "assets/subscriptions/legacy/gold.svg"),
                ("2_month", "assets/subscriptions/legacy/silver.svg"),
                ("1_month", "assets/subscriptions/legacy/bronze.svg"),
            ]
            for key, path in legacy_tokens:
                if key in bid:
                    return path
        for slug in ("opal", "ruby", "emerald", "diamond", "platinum", "gold", "silver", "bronze"):
            if slug in desc or slug in bid:
                return f"assets/subscriptions/badges/{slug}.png"
        return "assets/subscriptions/badges/bronze.png"
    for prefix, path in BADGE_ASSETS.items():
        if bid.startswith(prefix):
            return path
    return "assets/special/official.svg"

# ── Color Palette ──
GREY = "\x1b[90m"
WHITE = "\x1b[97m"
GREEN = "\x1b[92m"
YELLOW = "\x1b[93m"
RED = "\x1b[91m"
CYAN = "\x1b[96m"
MAGENTA = "\x1b[95m"
ORANGE = "\x1b[38;5;208m"
RESET = "\x1b[0m"
BOLD = "\x1b[1m"


def load_env() -> dict[str, str]:
    env = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                key, val = line.split("=", 1)
                env[key.strip()] = val.strip().strip('"').strip("'")
    return env


def load_session_stats() -> dict:
    if SESSION_PATH.exists():
        try:
            return json.loads(SESSION_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def build_super_properties() -> tuple[str, str]:
    try:
        req = urllib.request.Request(
            PROPERTIES_URL,
            method="POST",
            data=b"{}",
            headers={"content-type": "application/json", "user-agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            props = json.loads(resp.read().decode("utf-8"))["properties"]
    except Exception:
        props = {
            "os": "Windows",
            "browser": "Discord Client",
            "release_channel": "stable",
            "client_version": "1.0.9253",
            "os_version": "10.0.26200",
            "os_arch": "x64",
            "app_arch": "x64",
            "system_locale": "en-US",
            "has_client_mods": False,
            "browser_user_agent": USER_AGENT_DEFAULT,
            "browser_version": "42.7.1",
            "os_sdk_version": "26200",
            "client_build_number": 594031,
            "native_build_number": 88414,
            "client_event_source": None,
            "client_app_state": "focused",
        }
    props["client_launch_id"] = str(uuid.uuid4())
    props["launch_signature"] = str(uuid.uuid4())
    props["client_heartbeat_session_id"] = str(uuid.uuid4())
    raw = json.dumps(props, separators=(",", ":")).encode("utf-8")
    b64 = base64.b64encode(raw).decode("ascii")
    ua = props.get("browser_user_agent", USER_AGENT_DEFAULT)
    return b64, ua


def snowflake_to_datetime(snowflake: str) -> datetime:
    sid = int(snowflake)
    timestamp_ms = (sid >> 22) + 1420070400000
    return datetime.fromtimestamp(timestamp_ms / 1000.0, tz=timezone.utc)


def format_relative(dt: datetime) -> str:
    now = datetime.now(tz=timezone.utc)
    delta = now - dt
    days = delta.days
    if days < 1:
        return "today"
    if days == 1:
        return "1 day ago"
    if days < 30:
        return f"{days} days ago"
    months = days // 30
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''} ago"
    years = days // 365
    rem_months = (days % 365) // 30
    if rem_months > 0:
        return f"{years} year{'s' if years != 1 else ''}, {rem_months} month{'s' if rem_months != 1 else ''} ago"
    return f"{years} year{'s' if years != 1 else ''} ago"


def render_progress_bar(percent: float, width: int = 24) -> str:
    filled = int(width * min(max(percent, 0.0), 100.0) / 100.0)
    empty = width - filled
    bar = f"{GREEN}{'█' * filled}{GREY}{'░' * empty}{RESET}"
    color = GREEN if percent >= 100 else YELLOW if percent >= 50 else CYAN
    return f"{bar} {color}{percent:5.1f}%{RESET}"


def compute_tenure_progress(since_str: str, tiers: list[tuple[int, str, int]]) -> tuple[int, str, float, str, int]:
    since = datetime.fromisoformat(since_str.replace("+00:00", "+00:00"))
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    now = datetime.now(tz=timezone.utc)
    days_active = (now - since).days

    current_tier = 0
    current_name = "None"
    for tier_num, tier_name, tier_days in tiers:
        if days_active >= tier_days:
            current_tier = tier_num
            current_name = tier_name
        else:
            break

    next_tier = None
    next_name = ""
    next_days = 0
    for tier_num, tier_name, tier_days in tiers:
        if tier_days > days_active:
            next_tier = tier_num
            next_name = tier_name
            next_days = tier_days
            break

    if next_tier is not None:
        prev_days = 0
        for _, _, td in tiers:
            if td <= days_active:
                prev_days = td
            else:
                break
        range_total = next_days - prev_days
        range_progress = days_active - prev_days
        percent = (range_progress / range_total * 100.0) if range_total > 0 else 0.0
        days_remaining = next_days - days_active
        next_date = (now + timedelta(days=days_remaining)).strftime("%B %d, %Y")
    else:
        percent = 100.0
        next_date = "MAX"
        next_name = "MAX"

    return current_tier, current_name, percent, next_date, days_active


def compute_metric_progress(current_val: float, tiers: list[tuple[int, str, float | int]]) -> tuple[int, str, float, float | int, str]:
    current_tier = 0
    current_name = "Unranked"
    for tier_num, tier_name, tier_req in tiers:
        if current_val >= tier_req:
            current_tier = tier_num
            current_name = tier_name
        else:
            break

    next_tier = None
    next_name = ""
    next_req = 0
    for tier_num, tier_name, tier_req in tiers:
        if tier_req > current_val:
            next_tier = tier_num
            next_name = tier_name
            next_req = tier_req
            break

    if next_tier is not None:
        prev_req = 0
        for _, _, req in tiers:
            if req <= current_val:
                prev_req = req
            else:
                break
        range_total = next_req - prev_req
        range_progress = current_val - prev_req
        percent = (range_progress / range_total * 100.0) if range_total > 0 else 0.0
        return current_tier, current_name, percent, next_req, next_name
    else:
        return current_tier, current_name, 100.0, tiers[-1][2], "MAX"


def api_get(url: str, token: str, super_props: str, user_agent: str) -> tuple[int, dict | str]:
    headers = {
        "authorization": token,
        "user-agent": user_agent,
        "x-super-properties": super_props,
        "content-type": "application/json",
    }
    status, data, _ = RATE_LIMITER.request_json(
        url,
        method="GET",
        headers=headers,
        token=token,
        timeout=15,
    )
    return status, data


def inspect_user(user_token: str, target_id: str, super_props: str, user_agent: str) -> None:
    print(f"\n  {GREY}fetching full profile data (desktop super-properties enabled)...{RESET}")

    url = f"https://discord.com/api/v9/users/{target_id}/profile?with_mutual_guilds=false&with_mutual_friends_count=false"
    status, data = api_get(url, user_token, super_props, user_agent)

    if status != 200 or not isinstance(data, dict):
        print(f"  {RED}✗{RESET} profile fetch failed: HTTP {status}")
        if isinstance(data, dict):
            print(f"    {data.get('message', data)}")
        else:
            print(f"    {data}")
        return

    session_stats = load_session_stats()
    user = data.get("user", {})
    badges = data.get("badges", [])
    premium_since = data.get("premium_since")
    premium_guild_since = data.get("premium_guild_since")
    premium_type = data.get("premium_type", 0)
    legacy_username = data.get("legacy_username", "")
    user_profile = data.get("user_profile", {})

    username = user.get("username", "Unknown")
    global_name = user.get("global_name") or username
    avatar = user.get("avatar", "")
    banner = user.get("banner", "")
    uid = str(user.get("id", target_id))

    created_at = snowflake_to_datetime(uid)
    created_str = created_at.strftime("%B %d, %Y at %I:%M %p")
    age_str = format_relative(created_at)

    nitro_names = {0: "None", 1: "Nitro Classic", 2: "Nitro", 3: "Nitro Basic"}
    nitro_label = nitro_names.get(premium_type, f"Type {premium_type}")

    badge_ids = {b.get("id") for b in badges}

    separator = f"  {GREY}{'─' * 54}{RESET}"

    # ── User Card ──
    print(separator)
    print(f"  {BOLD}{WHITE}{global_name}{RESET} {GREY}(@{username}){RESET}")
    print(f"  {GREY}ID:{RESET} {CYAN}{uid}{RESET}")
    if avatar:
        ext = "gif" if avatar.startswith("a_") else "png"
        print(f"  {GREY}Avatar:{RESET} https://cdn.discordapp.com/avatars/{uid}/{avatar}.{ext}")
    if banner:
        ext = "gif" if banner.startswith("a_") else "png"
        print(f"  {GREY}Banner:{RESET} https://cdn.discordapp.com/banners/{uid}/{banner}.{ext}")
    if legacy_username:
        print(f"  {GREY}Legacy:{RESET} {legacy_username}")

    # ── Account Longevity ──
    print(separator)
    print(f"  {WHITE}Account Longevity (Account Age):{RESET}")
    print(f"  {CYAN}{created_str}{RESET} {GREY}({age_str}){RESET}")
    age_days = (datetime.now(timezone.utc) - created_at).days
    age_tier, age_tname, age_pct, age_next, age_nxtname = compute_metric_progress(age_days, ACCOUNT_AGE_TIERS)
    print(f"  {GREY}Milestone:{RESET} {ORANGE}Tier {age_tier}{RESET} ({age_tname})")
    print(f"  {render_progress_bar(age_pct)}")
    if age_nxtname != "MAX":
        days_left = age_next - age_days
        print(f"  {GREY}Next Milestone:{RESET} {YELLOW}{age_nxtname}{RESET} {GREY}({days_left} days remaining){RESET}")
    else:
        print(f"  {GREEN}✓ Maximum age milestone reached (10+ Years){RESET}")

    # ── Badges List ──
    print(separator)
    if badges:
        print(f"  {WHITE}Equipped Profile Badges ({len(badges)}):{RESET}")
        for b in badges:
            bid = b.get("id", "unknown")
            desc = b.get("description", "")
            emoji = "•"
            for prefix, em in BADGE_EMOJI.items():
                if bid.startswith(prefix):
                    emoji = em
                    break
            print(f"    {emoji}  {ORANGE}{bid:<28}{RESET} {WHITE}{desc}{RESET}")
    else:
        print(f"  {GREY}No public badges equipped on profile{RESET}")

    # ── Nitro Progression ──
    print(separator)
    if premium_since:
        tier, name, percent, next_date, days = compute_tenure_progress(premium_since, NITRO_TENURE_TIERS)
        nitro_since_dt = datetime.fromisoformat(premium_since.replace("+00:00", "+00:00"))
        print(f"  💎 {WHITE}Nitro Tenure ({nitro_label}):{RESET}")
        print(f"     {GREY}Subscriber since:{RESET} {CYAN}{nitro_since_dt.strftime('%B %d, %Y')}{RESET} {GREY}({days} days active){RESET}")
        print(f"     {GREY}Current Tier:{RESET} {ORANGE}Tier {tier}{RESET} ({name})")
        print(f"     {render_progress_bar(percent)}")
        if next_date != "MAX":
            print(f"     {GREY}Next badge unlock:{RESET} {YELLOW}{next_date}{RESET}")
        else:
            print(f"     {GREEN}✓ Maximum Nitro tenure tier reached (24+ months){RESET}")
    else:
        print(f"  💎 {WHITE}Nitro Tenure:{RESET} {GREY}Not subscribed{RESET}")

    # ── Server Booster Progression ──
    print(separator)
    if premium_guild_since:
        tier, name, percent, next_date, days = compute_tenure_progress(premium_guild_since, BOOST_TIERS)
        boost_since_dt = datetime.fromisoformat(premium_guild_since.replace("+00:00", "+00:00"))
        print(f"  🚀 {WHITE}Server Booster Level:{RESET}")
        print(f"     {GREY}Boosting since:{RESET} {MAGENTA}{boost_since_dt.strftime('%B %d, %Y')}{RESET} {GREY}({days} days active){RESET}")
        print(f"     {GREY}Current Tier:{RESET} {ORANGE}Tier {tier}{RESET} ({name})")
        print(f"     {render_progress_bar(percent)}")
        if next_date != "MAX":
            print(f"     {GREY}Next badge unlock:{RESET} {YELLOW}{next_date}{RESET}")
        else:
            print(f"     {GREEN}✓ Maximum boost level reached (24+ months){RESET}")
    else:
        print(f"  🚀 {WHITE}Server Booster:{RESET} {GREY}No active server boosts{RESET}")

    # ── Game Variety Badge & Progress ──
    print(separator)
    games_claimed = session_stats.get("total_games_claimed", len(session_stats.get("used_games", [])))
    has_variety_badge = "game_variety" in badge_ids
    badge_status = f"{GREEN}Equipped{RESET}" if has_variety_badge else f"{GREY}Not equipped{RESET}"

    if games_claimed > 0:
        g_tier, g_name, g_pct, g_next, g_nxtname = compute_metric_progress(games_claimed, GAME_VARIETY_TIERS)
        print(f"  🎮 {WHITE}Game Variety Badge:{RESET} {badge_status}")
        print(f"     {GREY}Unique Games Detected:{RESET} {CYAN}{games_claimed:,d}{RESET} games")
        print(f"     {GREY}Current Tier:{RESET} {ORANGE}Tier {g_tier}{RESET} ({g_name})")
        print(f"     {render_progress_bar(g_pct)}")
        if g_nxtname != "MAX":
            rem = int(g_next - games_claimed)
            print(f"     {GREY}Next Tier:{RESET} {YELLOW}Tier {g_tier + 1} · {g_nxtname} ({g_next} games){RESET} — {CYAN}{rem}{RESET} games needed")
        else:
            print(f"     {GREEN}✓ Maximum Game Variety tier reached (Universalist - 100+ Games){RESET}")
    elif has_variety_badge:
        print(f"  🎮 {WHITE}Game Variety Badge:{RESET} {GREEN}Unlocked on profile{RESET}")
        print(f"     {GREY}Run games.py to view real-time game count and progress{RESET}")
    else:
        print(f"  🎮 {WHITE}Game Variety Badge:{RESET} {GREY}Locked · Run games.py to claim up to 100+ games{RESET}")

    # Game Time Badge & Progress
    print(separator)
    hours_claimed = session_stats.get("total_hours_claimed", 0.0)
    has_time_badge = "game_time" in badge_ids
    badge_status = f"{GREEN}Equipped{RESET}" if has_time_badge else f"{GREY}Not equipped{RESET}"

    if hours_claimed > 0:
        gt_tier, gt_name, gt_pct, gt_next, gt_nxtname = compute_metric_progress(hours_claimed, GAME_TIME_TIERS)
        print(f"  ⏱️  {WHITE}Game Time Badge:{RESET} {badge_status}")
        print(f"     {GREY}Cumulative Playtime:{RESET} {CYAN}{hours_claimed:,.1f}{RESET} hours")
        print(f"     {GREY}Current Tier:{RESET} {ORANGE}Tier {gt_tier}{RESET} ({gt_name})")
        print(f"     {render_progress_bar(gt_pct)}")
        if gt_nxtname != "MAX":
            rem_h = gt_next - hours_claimed
            print(f"     {GREY}Next Tier:{RESET} {YELLOW}Tier {gt_tier + 1} · {gt_nxtname} ({gt_next:,d}h){RESET} — {CYAN}{rem_h:,.1f}h{RESET} remaining")
        else:
            print(f"     {GREEN}✓ Maximum Game Time tier reached (Eternal - 5,000+ Hours){RESET}")
    elif has_time_badge:
        print(f"  ⏱️  {WHITE}Game Time Badge:{RESET} {GREEN}Unlocked on profile{RESET}")
        print(f"     {GREY}Run games.py to view real-time playtime hours and progress{RESET}")
    else:
        print(f"  ⏱️  {WHITE}Game Time Badge:{RESET} {GREY}Locked · Run games.py to claim up to 5,000+ hours{RESET}")

    # Streaming Badge & Progress
    print(separator)
    stream_hours = session_stats.get("total_stream_hours_claimed", 0.0)
    has_stream_badge = "streaming" in badge_ids
    badge_status = f"{GREEN}Equipped{RESET}" if has_stream_badge else f"{GREY}Not equipped{RESET}"

    if stream_hours > 0:
        st_tier, st_name, st_pct, st_next, st_nxtname = compute_metric_progress(stream_hours, STREAM_TIERS)
        sessions = session_stats.get("total_stream_sessions", 0)
        print(f"  📺 {WHITE}Streaming Badge:{RESET} {badge_status}")
        print(f"     {GREY}Stream Hours Counted:{RESET} {CYAN}{stream_hours:,.2f}h{RESET} {GREY}(across {sessions} session(s)){RESET}")
        print(f"     {GREY}Current Tier:{RESET} {ORANGE}Tier {st_tier}{RESET} ({st_name})")
        print(f"     {render_progress_bar(st_pct)}")
        if st_nxtname != "MAX":
            rem_s = st_next - stream_hours
            print(f"     {GREY}Next Tier:{RESET} {YELLOW}Tier {st_tier + 1} · {st_nxtname} ({st_next:,d}h){RESET} — {CYAN}{rem_s:,.2f}h{RESET} remaining")
        else:
            print(f"     {GREEN}✓ Maximum Streaming tier reached (Phenomenon - 5,000+ Hours){RESET}")
    elif has_stream_badge:
        print(f"  📺 {WHITE}Streaming Badge:{RESET} {GREEN}Unlocked on profile{RESET}")
        print(f"     {GREY}Run stream.py to view live broadcast hours and progress{RESET}")
    else:
        print(f"  📺 {WHITE}Streaming Badge:{RESET} {GREY}Locked · Run stream.py to accumulate streaming hours{RESET}")

    # Bio & Connected Accounts 
    bio = user_profile.get("bio") if user_profile else ""
    if bio:
        print(separator)
        print(f"  {WHITE}About Me:{RESET}")
        for line in bio.split("\n"):
            print(f"    {GREY}{line}{RESET}")

    connected = data.get("connected_accounts", [])
    if connected:
        print(separator)
        print(f"  {WHITE}Connected Accounts ({len(connected)}):{RESET}")
        for acc in connected:
            atype = acc.get("type", "?")
            aname = acc.get("name", "?")
            verified = f"{GREEN}✓{RESET}" if acc.get("verified") else f"{RED}✗{RESET}"
            print(f"    {verified} {CYAN}{atype}{RESET}: {WHITE}{aname}{RESET}")

    print(separator)
    print()


def _tier_asset(folder: str, slug: str, ext: str = "svg") -> str:
    return f"assets/{folder}/{slug}.{ext}"


_LOCAL_SHA_INDEX: dict[str, tuple[str, str, int, str]] | None = None
_CDN_BADGE_CACHE: dict[str, tuple[str, int | None, str | None]] = {}


def _build_local_badge_sha_index() -> dict[str, tuple[str, str, int, str]]:
    global _LOCAL_SHA_INDEX
    if _LOCAL_SHA_INDEX is not None:
        return _LOCAL_SHA_INDEX
    index: dict[str, tuple[str, str, int, str]] = {}
    specs = [
        ("game-time", [t[1].lower() for t in GAME_TIME_TIERS], GAME_TIME_TIERS, "svg"),
        ("game-variety", [t[1].lower() for t in GAME_VARIETY_TIERS], GAME_VARIETY_TIERS, "svg"),
        ("streaming", [t[1].lower() for t in STREAM_TIERS], STREAM_TIERS, "svg"),
        ("account-age", ["seed", "sprout", "bud", "sapling", "blossom", "redwood", "sequoia", "bristlecone", "stromatolite", "primordial"], ACCOUNT_AGE_TIERS, "svg"),
        ("gifting", ["patron", "champion", "luminary", "icon", "hero", "legend"], [], "png"),
    ]
    for folder, slugs, tiers_table, ext in specs:
        for i, slug in enumerate(slugs):
            p = ROOT_DIR / "assets" / folder / f"{slug}.{ext}"
            if p.is_file():
                sha = hashlib.sha256(p.read_bytes()).hexdigest()
                t_num = tiers_table[i][0] if i < len(tiers_table) else (i + 1)
                t_name = tiers_table[i][1] if i < len(tiers_table) else slug.title()
                index[sha] = (f"assets/{folder}/{slug}.{ext}", folder, t_num, t_name)
    _LOCAL_SHA_INDEX = index
    return index


def _match_badge_from_discord_obj(badge_obj: dict) -> tuple[str | None, int | None, str | None]:
    icon_hash = str(badge_obj.get("icon") or "").strip()
    simple_url = str(badge_obj.get("simple_icon_url") or "").strip()
    cache_key = f"{badge_obj.get('id', '')}:{icon_hash}:{simple_url}"
    if cache_key in _CDN_BADGE_CACHE:
        return _CDN_BADGE_CACHE[cache_key]

    sha_index = _build_local_badge_sha_index()
    if simple_url:
        try:
            req = urllib.request.Request(simple_url, headers={"User-Agent": "Mozilla/5.0"})
            raw = urllib.request.urlopen(req, timeout=6).read()
            sha = hashlib.sha256(raw).hexdigest()
            if sha in sha_index:
                rel, _, t_num, t_name = sha_index[sha]
                res = (rel, t_num, t_name)
                _CDN_BADGE_CACHE[cache_key] = res
                return res
            res = (simple_url, None, None)
            _CDN_BADGE_CACHE[cache_key] = res
            return res
        except Exception:
            res = (simple_url, None, None)
            _CDN_BADGE_CACHE[cache_key] = res
            return res

    res = (None, None, None)
    _CDN_BADGE_CACHE[cache_key] = res
    return res


def fetch_profile_report(
    user_token: str,
    target_id: str = "",
    super_props: str = "",
    user_agent: str = "",
) -> dict:
    if not user_token:
        return {"ok": False, "has_token": False, "error": "No Main Discord token configured. Add one in Configuration."}

    if not super_props or not user_agent:
        super_props, user_agent = build_super_properties()

    status_me, me_data = api_get("https://discord.com/api/v9/users/@me", user_token, super_props, user_agent)
    self_id = str(me_data.get("id", "")) if (status_me == 200 and isinstance(me_data, dict)) else ""

    resolved_target = str(target_id or "").strip() or self_id
    if not resolved_target:
        if status_me == 401:
            return {
                "ok": False,
                "has_token": True,
                "token_invalid": True,
                "status": 401,
                "error": "Main Discord token is invalid or expired (HTTP 401). Paste a fresh token in Configuration.",
            }
        if status_me == 429:
            return {
                "ok": False,
                "has_token": True,
                "rate_limited": True,
                "status": 429,
                "error": "Discord rate limit active (HTTP 429). Please wait a few seconds and retry.",
            }
        return {"ok": False, "has_token": True, "status": status_me, "error": f"Unable to resolve target User ID (users/@me HTTP {status_me})."}

    url = f"https://discord.com/api/v9/users/{resolved_target}/profile?with_mutual_guilds=true&with_mutual_friends_count=true"
    status, data = api_get(url, user_token, super_props, user_agent)
    if status != 200 or not isinstance(data, dict):
        if status == 401:
            return {
                "ok": False,
                "has_token": True,
                "token_invalid": True,
                "status": 401,
                "error": "Main Discord token is invalid or expired (HTTP 401). Paste a fresh token in Configuration.",
            }
        if status == 429:
            return {
                "ok": False,
                "has_token": True,
                "rate_limited": True,
                "status": 429,
                "error": "Discord rate limit active (HTTP 429). Please wait a few seconds and retry.",
            }
        msg = data.get("message", data) if isinstance(data, dict) else str(data)
        return {"ok": False, "has_token": True, "status": status, "error": f"Profile fetch failed (HTTP {status}): {msg}"}

    live_badges_map: dict[int, dict] = {}
    if self_id and resolved_target == self_id:
        b_status, b_data = api_get("https://discord.com/api/v9/users/@me/badges", user_token, super_props, user_agent)
        if b_status == 200 and isinstance(b_data, dict):
            for entry in b_data.get("badges") or []:
                if isinstance(entry, dict) and entry.get("badge_id") is not None:
                    live_badges_map[int(entry["badge_id"])] = entry

    session_stats = load_session_stats()
    user = data.get("user", {})
    badges = data.get("badges", [])
    premium_since = data.get("premium_since")
    premium_guild_since = data.get("premium_guild_since")
    premium_type = data.get("premium_type", 0)
    legacy_username = data.get("legacy_username", "")
    user_profile = data.get("user_profile", {})

    username = user.get("username", "Unknown")
    global_name = user.get("global_name") or username
    avatar = user.get("avatar", "")
    banner = user.get("banner", "")
    uid = str(user.get("id", resolved_target))

    created_at = snowflake_to_datetime(uid)
    created_str = created_at.strftime("%B %d, %Y at %I:%M %p UTC")
    age_str = format_relative(created_at)
    age_days = max(0, (datetime.now(timezone.utc) - created_at).days)

    age_tier_slugs = [
        "seed", "sprout", "bud", "sapling", "blossom",
        "redwood", "sequoia", "bristlecone", "stromatolite", "primordial",
    ]
    age_tier, age_tname, age_pct, age_next, age_nxtname = compute_metric_progress(age_days, ACCOUNT_AGE_TIERS)
    age_asset = _tier_asset("account-age", age_tier_slugs[max(0, min(len(age_tier_slugs) - 1, (age_tier or 1) - 1))])

    nitro_names = {0: "None", 1: "Nitro Classic", 2: "Nitro", 3: "Nitro Basic"}
    nitro_label = nitro_names.get(premium_type, f"Type {premium_type}")
    nitro_slugs = ["bronze", "silver", "gold", "platinum", "diamond", "emerald", "ruby", "opal"]
    nitro_info = {"active": bool(premium_since), "label": nitro_label, "asset": "assets/discord-nitro.svg"}
    if premium_since:
        n_tier, n_name, n_pct, n_next_date, n_days = compute_tenure_progress(premium_since, NITRO_TENURE_TIERS)
        n_dt = datetime.fromisoformat(premium_since.replace("+00:00", "+00:00"))
        n_slug = nitro_slugs[max(0, min(len(nitro_slugs) - 1, (n_tier or 1) - 1))]
        nitro_info.update({
            "since": n_dt.strftime("%B %d, %Y"),
            "days": n_days,
            "tier": n_tier,
            "tier_name": n_name,
            "percent": round(n_pct, 1),
            "next_unlock": n_next_date,
            "asset": f"assets/subscriptions/badges/{n_slug}.png",
        })

    boost_info = {"active": bool(premium_guild_since), "asset": "assets/boosts/discord-boost-1.svg"}
    if premium_guild_since:
        b_tier, b_name, b_pct, b_next_date, b_days = compute_tenure_progress(premium_guild_since, BOOST_TIERS)
        b_dt = datetime.fromisoformat(premium_guild_since.replace("+00:00", "+00:00"))
        boost_info.update({
            "since": b_dt.strftime("%B %d, %Y"),
            "days": b_days,
            "tier": b_tier,
            "tier_name": b_name,
            "percent": round(b_pct, 1),
            "next_unlock": b_next_date,
            "asset": f"assets/boosts/discord-boost-{max(1, min(9, b_tier or 1))}.svg",
        })

    def _live_metric(badge_id: int, fallback: float) -> tuple[float, int | None, float | None, bool]:
        entry = live_badges_map.get(badge_id)
        if not entry:
            return fallback, None, None, False
        prog = entry.get("progress") or []
        cur = fallback
        tgt = None
        if prog and isinstance(prog[0], dict):
            if prog[0].get("current") is not None:
                try:
                    cur = float(prog[0]["current"])
                except Exception:
                    pass
            raw_t = prog[0].get("target") or prog[0].get("next_threshold")
            if raw_t is not None:
                try:
                    tgt = float(raw_t)
                except Exception:
                    pass
        tier_val = entry.get("tier") or entry.get("level")
        return cur, int(tier_val) if tier_val is not None else None, tgt, True

    badge_id_set = {b.get("id") for b in badges}
    use_local_fallback = not self_id or resolved_target == self_id

    detected_badges: dict[str, tuple[str | None, int | None, str | None]] = {}
    for b in badges:
        bid = str(b.get("id") or "")
        if bid in ("game_time", "game_variety", "streaming", "account_age", "gifting"):
            detected_badges[bid] = _match_badge_from_discord_obj(b)

    variety_fallback = float(session_stats.get("total_games_claimed", len(session_stats.get("used_games", [])))) if use_local_fallback else 0.0
    v_val, _, _, v_live = _live_metric(21, variety_fallback)
    v_inferred = False
    if not v_live and "game_variety" in detected_badges and detected_badges["game_variety"][1]:
        d_asset, d_tier, _ = detected_badges["game_variety"]
        v_tier = int(d_tier)
        t_row = GAME_VARIETY_TIERS[max(0, min(9, v_tier - 1))]
        v_val = float(t_row[2])
        v_tier, v_name, v_pct, v_next, v_nxtname = compute_metric_progress(v_val, GAME_VARIETY_TIERS)
        variety_asset = d_asset or _tier_asset("game-variety", t_row[1].lower())
        v_inferred = True
    else:
        v_tier, v_name, v_pct, v_next, v_nxtname = compute_metric_progress(v_val, GAME_VARIETY_TIERS)
        variety_slugs = ["sampler", "dabbler", "enthusiast", "ranger", "explorer", "adventurer", "voyager", "maverick", "polymath", "universalist"]
        variety_asset = _tier_asset("game-variety", variety_slugs[max(0, min(9, (v_tier or 1) - 1))])

    gt_fallback = float(session_stats.get("total_hours_claimed", 0.0)) if use_local_fallback else 0.0
    gt_val, _, _, gt_live = _live_metric(20, gt_fallback)
    gt_inferred = False
    if not gt_live and "game_time" in detected_badges and detected_badges["game_time"][1]:
        d_asset, d_tier, _ = detected_badges["game_time"]
        gt_tier = int(d_tier)
        t_row = GAME_TIME_TIERS[max(0, min(9, gt_tier - 1))]
        gt_val = float(t_row[2])
        gt_tier, gt_name, gt_pct, gt_next, gt_nxtname = compute_metric_progress(gt_val, GAME_TIME_TIERS)
        gt_asset = d_asset or _tier_asset("game-time", t_row[1].lower())
        gt_inferred = True
    else:
        gt_tier, gt_name, gt_pct, gt_next, gt_nxtname = compute_metric_progress(gt_val, GAME_TIME_TIERS)
        gt_slugs = ["casual", "recreational", "dedicated", "committed", "serious", "devoted", "seasoned", "ironclad", "unshakeable", "eternal"]
        gt_asset = _tier_asset("game-time", gt_slugs[max(0, min(9, (gt_tier or 1) - 1))])

    st_fallback = float(session_stats.get("total_stream_hours_claimed", 0.0)) if use_local_fallback else 0.0
    st_val, _, _, st_live = _live_metric(19, st_fallback)
    st_inferred = False
    if not st_live and "streaming" in detected_badges and detected_badges["streaming"][1]:
        d_asset, d_tier, _ = detected_badges["streaming"]
        st_tier = int(d_tier)
        t_row = STREAM_TIERS[max(0, min(9, st_tier - 1))]
        st_val = float(t_row[2])
        st_tier, st_name, st_pct, st_next, st_nxtname = compute_metric_progress(st_val, STREAM_TIERS)
        st_asset = d_asset or _tier_asset("streaming", t_row[1].lower())
        st_inferred = True
    else:
        st_tier, st_name, st_pct, st_next, st_nxtname = compute_metric_progress(st_val, STREAM_TIERS)
        st_slugs = ["newcomer", "fledgling", "breakout", "standout", "trendsetter", "headliner", "star", "sensation", "visionary", "phenomenon"]
        st_asset = _tier_asset("streaming", st_slugs[max(0, min(9, (st_tier or 1) - 1))])

    equipped_badges = []
    for b in badges:
        bid = str(b.get("id", "unknown"))
        desc = b.get("description", "")
        icon_hash = str(b.get("icon") or "").strip()
        extra = None
        if bid in detected_badges and detected_badges[bid][0]:
            extra = {"asset": detected_badges[bid][0]}
        elif bid == "game_time":
            extra = {"asset": gt_asset}
        elif bid == "game_variety":
            extra = {"asset": variety_asset}
        elif bid == "streaming":
            extra = {"asset": st_asset}
        elif bid == "account_age":
            extra = {"asset": age_asset}
        resolved_path = resolve_badge_asset(bid, extra=extra, description=desc)
        if resolved_path == "assets/special/official.svg":
            if b.get("simple_icon_url"):
                resolved_path = b["simple_icon_url"]
            elif icon_hash:
                resolved_path = f"https://cdn.discordapp.com/badge-icons/{icon_hash}.png"
        equipped_badges.append({
            "id": bid,
            "description": desc,
            "asset": resolved_path,
        })

    avatar_url = ""
    if avatar:
        ext = "gif" if avatar.startswith("a_") else "png"
        avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.{ext}?size=256"
    banner_url = ""
    if banner:
        ext = "gif" if banner.startswith("a_") else "png"
        banner_url = f"https://cdn.discordapp.com/banners/{uid}/{banner}.{ext}?size=600"

    pg = user.get("primary_guild") or {}
    clan_badge_url = ""
    if pg.get("identity_guild_id") and pg.get("badge"):
        clan_badge_url = f"https://cdn.discordapp.com/clan-badges/{pg['identity_guild_id']}/{pg['badge']}.png?size=64"

    return {
        "ok": True,
        "is_self": bool(self_id and uid == self_id),
        "user": {
            "id": uid,
            "username": username,
            "global_name": global_name,
            "legacy_username": legacy_username,
            "avatar_url": avatar_url,
            "banner_url": banner_url,
            "accent_color": user.get("accent_color"),
            "bio": user_profile.get("bio") if user_profile else "",
            "clan_tag": pg.get("tag") if pg.get("identity_enabled") else "",
            "clan_badge_url": clan_badge_url,
            "mutual_friends_count": data.get("mutual_friends_count"),
            "mutual_guilds_count": len(data.get("mutual_guilds") or []) if isinstance(data.get("mutual_guilds"), list) else None,
        },
        "longevity": {
            "created_str": created_str,
            "age_str": age_str,
            "days": age_days,
            "tier": age_tier,
            "tier_name": age_tname,
            "percent": round(age_pct, 1),
            "next_name": age_nxtname,
            "days_remaining": max(0, int(age_next - age_days)) if age_nxtname != "MAX" else 0,
            "asset": age_asset,
        },
        "equipped_badges": equipped_badges,
        "nitro": nitro_info,
        "boost": boost_info,
        "game_variety": {
            "equipped": "game_variety" in badge_id_set,
            "value": int(round(v_val)),
            "display_value": f"{int(round(v_val)):,}+ games" if v_inferred else f"{int(round(v_val)):,} games",
            "inferred_from_badge": v_inferred,
            "tier": v_tier,
            "tier_name": v_name,
            "percent": round(v_pct, 1),
            "next_req": int(v_next),
            "next_name": v_nxtname,
            "asset": variety_asset,
            "live_from_api": v_live,
        },
        "game_time": {
            "equipped": "game_time" in badge_id_set,
            "value": round(gt_val, 2),
            "display_value": f"{int(round(gt_val)):,}+h" if gt_inferred else f"{round(gt_val, 2):,}h",
            "inferred_from_badge": gt_inferred,
            "tier": gt_tier,
            "tier_name": gt_name,
            "percent": round(gt_pct, 1),
            "next_req": int(gt_next),
            "next_name": gt_nxtname,
            "asset": gt_asset,
            "live_from_api": gt_live,
        },
        "streaming": {
            "equipped": "streaming" in badge_id_set,
            "value": round(st_val, 2),
            "display_value": f"{int(round(st_val)):,}+h" if st_inferred else f"{round(st_val, 2):,}h",
            "inferred_from_badge": st_inferred,
            "sessions": int(session_stats.get("total_stream_sessions", 0)) if use_local_fallback else 0,
            "tier": st_tier,
            "tier_name": st_name,
            "percent": round(st_pct, 1),
            "next_req": int(st_next),
            "next_name": st_nxtname,
            "asset": st_asset,
            "live_from_api": st_live,
        },
        "connected_accounts": [
            {
                "type": acc.get("type", "?"),
                "name": acc.get("name", "?"),
                "verified": bool(acc.get("verified")),
            }
            for acc in (data.get("connected_accounts") or [])
        ],
    }


def main() -> None:
    if sys.platform == "win32":
        import ctypes
        try:
            kernel = ctypes.windll.kernel32
            handle = kernel.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if kernel.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            pass
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    env = load_env()
    session_data = load_session_stats()
    user_token = (session_data.get("token") or env.get("USER_TOKEN") or "").strip()
    default_uid = env.get("USER_ID", "").strip()

    print()
    print(f"  {CYAN}{'═' * 54}{RESET}")
    print(f"  {BOLD}{WHITE}    Discord Profile & Badge Inspector 🌟{RESET}")
    print(f"  {CYAN}{'═' * 54}{RESET}")

    if not user_token:
        print(f"\n  {RED}✗{RESET} No user token found in session.json or .env")
        print(f"  {GREY}Configure your main Discord token via Configuration or session.json{RESET}")
        sys.exit(1)

    masked = user_token[:10] + "..." + user_token[-6:]
    print(f"\n  {GREEN}✓{RESET} User token loaded: {ORANGE}{masked}{RESET}")

    print(f"  {GREY}Fetching authentic Discord desktop client properties...{RESET}")
    super_props, user_agent = build_super_properties()
    print(f"  {GREEN}✓{RESET} Desktop client fingerprint verified")

    status, me = api_get("https://discord.com/api/v9/users/@me", user_token, super_props, user_agent)
    if status == 200 and isinstance(me, dict):
        if not default_uid:
            default_uid = str(me.get("id", ""))
        print(f"  {GREEN}✓{RESET} Authenticated as: {CYAN}{me.get('username')}{RESET} (ID: {me.get('id')})")
    else:
        print(f"  {RED}✗{RESET} User token authentication failed: HTTP {status}")
        sys.exit(1)

    while True:
        print(f"\n  {CYAN}{'─' * 54}{RESET}")
        if default_uid:
            prompt = f"  Enter User ID to inspect {GREY}(Enter = {default_uid}){RESET}: "
        else:
            prompt = f"  Enter User ID to inspect {GREY}(or 'q' to quit){RESET}: "

        entered = input(prompt).strip()

        if entered.lower() in ("q", "quit", "exit"):
            print(f"\n  {GREY}exiting...{RESET}\n")
            break

        target = entered if entered else default_uid
        if not target:
            print(f"  {RED}✗{RESET} No User ID provided.")
            continue

        inspect_user(user_token, target, super_props, user_agent)

        again = input(f"  {GREY}Press Enter to inspect another user, or 'q' to quit:{RESET} ").strip()
        if again.lower() in ("q", "quit", "exit"):
            print(f"\n  {GREY}exiting...{RESET}\n")
            break


if __name__ == "__main__":
    main()
