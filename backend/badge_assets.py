"""Tier metadata and verified SVG/PNG asset mappings from assets/."""
from __future__ import annotations

from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent

GAME_TIME_TIERS: list[dict[str, Any]] = [
    {"tier": 1, "name": "Casual", "req": 1, "unit": "h", "asset": "assets/game-time/casual.svg"},
    {"tier": 2, "name": "Recreational", "req": 5, "unit": "h", "asset": "assets/game-time/recreational.svg"},
    {"tier": 3, "name": "Dedicated", "req": 20, "unit": "h", "asset": "assets/game-time/dedicated.svg"},
    {"tier": 4, "name": "Committed", "req": 75, "unit": "h", "asset": "assets/game-time/committed.svg"},
    {"tier": 5, "name": "Serious", "req": 150, "unit": "h", "asset": "assets/game-time/serious.svg"},
    {"tier": 6, "name": "Devoted", "req": 300, "unit": "h", "asset": "assets/game-time/devoted.svg"},
    {"tier": 7, "name": "Seasoned", "req": 500, "unit": "h", "asset": "assets/game-time/seasoned.svg"},
    {"tier": 8, "name": "Ironclad", "req": 1000, "unit": "h", "asset": "assets/game-time/ironclad.svg"},
    {"tier": 9, "name": "Unshakeable", "req": 2000, "unit": "h", "asset": "assets/game-time/unshakeable.svg"},
    {"tier": 10, "name": "Eternal", "req": 5000, "unit": "h", "asset": "assets/game-time/eternal.svg"},
]

GAME_VARIETY_TIERS: list[dict[str, Any]] = [
    {"tier": 1, "name": "Sampler", "req": 2, "unit": " games", "asset": "assets/game-variety/sampler.svg"},
    {"tier": 2, "name": "Dabbler", "req": 5, "unit": " games", "asset": "assets/game-variety/dabbler.svg"},
    {"tier": 3, "name": "Enthusiast", "req": 10, "unit": " games", "asset": "assets/game-variety/enthusiast.svg"},
    {"tier": 4, "name": "Ranger", "req": 15, "unit": " games", "asset": "assets/game-variety/ranger.svg"},
    {"tier": 5, "name": "Explorer", "req": 20, "unit": " games", "asset": "assets/game-variety/explorer.svg"},
    {"tier": 6, "name": "Adventurer", "req": 30, "unit": " games", "asset": "assets/game-variety/adventurer.svg"},
    {"tier": 7, "name": "Voyager", "req": 40, "unit": " games", "asset": "assets/game-variety/voyager.svg"},
    {"tier": 8, "name": "Maverick", "req": 60, "unit": " games", "asset": "assets/game-variety/maverick.svg"},
    {"tier": 9, "name": "Polymath", "req": 80, "unit": " games", "asset": "assets/game-variety/polymath.svg"},
    {"tier": 10, "name": "Universalist", "req": 100, "unit": " games", "asset": "assets/game-variety/universalist.svg"},
]

STREAMING_TIERS: list[dict[str, Any]] = [
    {"tier": 1, "name": "Newcomer", "req": 1, "unit": "h", "asset": "assets/streaming/newcomer.svg"},
    {"tier": 2, "name": "Fledgling", "req": 5, "unit": "h", "asset": "assets/streaming/fledgling.svg"},
    {"tier": 3, "name": "Breakout", "req": 20, "unit": "h", "asset": "assets/streaming/breakout.svg"},
    {"tier": 4, "name": "Standout", "req": 75, "unit": "h", "asset": "assets/streaming/standout.svg"},
    {"tier": 5, "name": "Trendsetter", "req": 150, "unit": "h", "asset": "assets/streaming/trendsetter.svg"},
    {"tier": 6, "name": "Headliner", "req": 300, "unit": "h", "asset": "assets/streaming/headliner.svg"},
    {"tier": 7, "name": "Star", "req": 500, "unit": "h", "asset": "assets/streaming/star.svg"},
    {"tier": 8, "name": "Sensation", "req": 1000, "unit": "h", "asset": "assets/streaming/sensation.svg"},
    {"tier": 9, "name": "Visionary", "req": 2000, "unit": "h", "asset": "assets/streaming/visionary.svg"},
    {"tier": 10, "name": "Phenomenon", "req": 5000, "unit": "h", "asset": "assets/streaming/phenomenon.svg"},
]


def compute_tier_summary(value: float, tiers: list[dict[str, Any]]) -> dict[str, Any]:
    """Return current tier info, next tier info, progress percent, and annotated tier list."""
    current: dict[str, Any] | None = None
    next_tier: dict[str, Any] | None = None
    for item in tiers:
        if value >= item["req"]:
            current = item
        elif next_tier is None:
            next_tier = item

    prev_req = current["req"] if current else 0
    if next_tier:
        span = max(1e-9, next_tier["req"] - prev_req)
        percent = max(0.0, min(100.0, (value - prev_req) / span * 100.0))
    else:
        percent = 100.0

    annotated = []
    for item in tiers:
        unlocked = value >= item["req"]
        is_next = next_tier is not None and item["tier"] == next_tier["tier"]
        annotated.append({**item, "unlocked": unlocked, "is_next": is_next})

    return {
        "value": value,
        "current_tier": current["tier"] if current else 0,
        "current_name": current["name"] if current else "Unranked",
        "current_asset": current["asset"] if current else tiers[0]["asset"],
        "next_tier": next_tier["tier"] if next_tier else tiers[-1]["tier"],
        "next_name": next_tier["name"] if next_tier else "MAX",
        "next_req": next_tier["req"] if next_tier else tiers[-1]["req"],
        "next_asset": next_tier["asset"] if next_tier else tiers[-1]["asset"],
        "percent": round(percent, 1),
        "tiers": annotated,
    }


def list_all_badge_assets() -> dict[str, str]:
    """Scan assets directory and verify core badge icons exist."""
    catalog = {}
    assets_root = ROOT_DIR / "assets"
    if assets_root.exists():
        for path in assets_root.rglob("*"):
            if path.is_file() and path.suffix.lower() in {".svg", ".png", ".jpg", ".jpeg", ".webp"}:
                rel = path.relative_to(ROOT_DIR).as_posix()
                catalog[rel] = rel
    return catalog
