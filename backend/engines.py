"""Backend orchestration adapters connecting the web GUI to backend/games.py, backend/stream.py, and backend/profile.py."""
from __future__ import annotations

import base64
import collections
import json
import os
import queue
import random
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend import games, profile, stream  # noqa: E402
from backend.error_handler import ERROR_HANDLER  # noqa: E402
from backend.rate_limiter import RATE_LIMITER  # noqa: E402
from backend.badge_assets import (  # noqa: E402
    GAME_TIME_TIERS,
    GAME_VARIETY_TIERS,
    STREAMING_TIERS,
    compute_tier_summary,
)
from backend.badge_catalog import (  # noqa: E402
    BADGE_CATALOG,
    GIFTING_TIERS,
    GUILD_TAG_ICONS,
    HALL_OF_FAME_ITEMS,
    SERVER_BADGES,
    SPECIAL_FLAIRS,
)

ENV_PATH = ROOT_DIR / ".env"
SESSION_PATH = ROOT_DIR / "session.json"
PREFS_PATH = ROOT_DIR / "gui_prefs.json"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def _strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", str(text or ""))


def _secret_preview(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 12:
        return "*" * len(val)
    return f"{val[:6]}...{val[-4:]}"


class EventBus:
    """Thread-safe log ring buffer and SSE pub-sub broker."""

    def __init__(self, max_logs: int = 400) -> None:
        self._lock = threading.Lock()
        self._logs: collections.deque[dict[str, Any]] = collections.deque(maxlen=max_logs)
        self._subscribers: set[queue.Queue] = set()
        self._log_seq = 0
        self.mask_tokens = True
        self._secrets_fn = lambda: []

    def set_secrets_provider(self, fn: Any) -> None:
        self._secrets_fn = fn

    def _mask(self, text: str) -> str:
        clean = _strip_ansi(text)
        if not self.mask_tokens:
            return clean
        for sec in self._secrets_fn() or []:
            if sec and len(sec) >= 12 and sec in clean:
                clean = clean.replace(sec, _secret_preview(sec))
        return clean

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=200)
        with self._lock:
            self._subscribers.add(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            self._subscribers.discard(q)

    def publish(self, event_type: str, payload: Any) -> None:
        with self._lock:
            subs = list(self._subscribers)
        msg = {"event": event_type, "data": payload}
        for q in subs:
            try:
                q.put_nowait(msg)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(msg)
                except Exception:
                    pass

    def emit_log(self, category: str, level: str, target: str, detail: str = "") -> None:
        text = self._mask(f"{target} · {detail}".strip(" ·") if detail else target)
        with self._lock:
            self._log_seq += 1
            entry = {
                "id": self._log_seq,
                "ts": datetime.now().strftime("%H:%M:%S"),
                "category": category,
                "level": level,
                "target": _strip_ansi(target),
                "message": self._mask(detail) if detail else text,
                "full": text,
            }
            self._logs.append(entry)
        self.publish("log", entry)

    def recent_logs(self, limit: int = 200) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._logs)[-limit:]

    def clear_logs(self) -> None:
        with self._lock:
            self._logs.clear()
        self.publish("logs_cleared", {})


class ConsoleAdapter:
    """Drop-in replacement for stream.Console & games.TerminalInterface feeding EventBus."""

    GREY = ""
    WHITE = ""
    GREEN = ""
    YELLOW = ""
    RED = ""
    CYAN = ""
    MAGENTA = ""
    ORANGE = ""
    BLUE = ""
    BOLD = ""
    RESET = ""

    def __init__(self, bus: EventBus, category: str = "system") -> None:
        self.bus = bus
        self.category = category
        self.width = 72
        self._last_live_at = 0.0

    def create_border(self, char: str = "═") -> str:
        return char * 60

    def _line(self, glyph: str, target: str, detail: str, color: str) -> None:
        level_map = {"✓": "ok", "↗": "sent", "●": "live", "!": "warn", "✗": "err"}
        lvl = level_map.get(glyph, "info")
        cat = self._infer_category(target)
        self.bus.emit_log(cat, lvl, target, detail)

    def _infer_category(self, target: str) -> str:
        low = _strip_ansi(target).lower()
        if low in ("viewer", "alt"):
            return "watcher"
        if low in ("science", "consent", "badge"):
            return "science"
        if low in ("voice", "stream_rtc", "crypto", "dave", "stream"):
            return "stream"
        if low in ("game", "games", "standin", "daily", "variety", "schedule"):
            return "games"
        return self.category

    def ok(self, target: str, detail: str) -> None:
        self.bus.emit_log(self._infer_category(target), "ok", target, detail)

    def sent(self, target: str, detail: str) -> None:
        self.bus.emit_log(self._infer_category(target), "sent", target, detail)

    def live(self, target: str, detail: str) -> None:
        now = time.time()
        if now - self._last_live_at >= 2.0:
            self._last_live_at = now
            self.bus.emit_log(self._infer_category(target), "live", target, detail)

    def warn(self, target: str, detail: str) -> None:
        self.bus.emit_log(self._infer_category(target), "warn", target, detail)

    def err(self, target: str, detail: str) -> None:
        self.bus.emit_log(self._infer_category(target), "err", target, detail)

    def info(self, target_or_detail: str, detail: str = "") -> None:
        cat = self._infer_category(target_or_detail) if detail else self.category
        self.bus.emit_log(cat, "info", target_or_detail, detail)

    def rule(self, char: str = "─", color: str | None = None) -> None:
        pass

    def print_separator(self, char: str = "─") -> None:
        pass

    def clear(self) -> None:
        pass

    def banner(self) -> None:
        pass

    def success(self, target: str, message: str) -> None:
        self.ok(target, message)

    def dispatched(self, target: str, message: str) -> None:
        self.sent(target, message)

    def warning(self, target: str, message: str) -> None:
        self.warn(target, message)

    def failure(self, target: str, message: str) -> None:
        self.err(target, message)

    def log(self, message: str) -> None:
        self.info(message)

    def separator(self, char: str = "─") -> None:
        pass

    def clear_viewport(self) -> None:
        pass

    def display_header(self) -> None:
        pass


_SHARED_SESSION_LOCK = threading.Lock()
_SHARED_SESSION: stream.Session | None = None


def _shared_session() -> stream.Session:
    global _SHARED_SESSION
    with _SHARED_SESSION_LOCK:
        if _SHARED_SESSION is None:
            _SHARED_SESSION = stream.Session.new()
        return _SHARED_SESSION


def _shared_super_props() -> str:
    return _shared_session().super_props


def _shared_user_agent() -> str:
    props = _shared_session().props_dict or {}
    return str(props.get("browser_user_agent") or stream.USER_AGENT)


def _friendly_discord_error(status: int, action: str = "Discord API request", detail: str = "") -> str:
    if status == 401:
        return "Main Discord token is invalid or expired (HTTP 401). Paste a fresh token in Configuration."
    if status == 403:
        return f"{action} was blocked (HTTP 403). Check permissions or Cloudflare clearance cookie."
    if status == 429:
        return "Discord rate limit active (HTTP 429). Please wait a few seconds and retry."
    if status == 0:
        return f"Network error during {action}. Check your internet connection."
    msg = f"{action} failed (HTTP {status})"
    return f"{msg}: {detail}" if detail else msg


class CredentialsStore:
    """Manages session.json, .env, and GUI preferences safely."""

    SESSION_DEFAULTS: dict[str, Any] = {
        "token": "",
        "cookie": "",
        "fingerprint": "",
        "analytics_token": "",
        "fetched_at": 0,
        "used_games": [],
        "total_games_claimed": 0,
        "total_hours_claimed": 0.0,
        "viewer_token": "",
        "last_guild_id": "",
        "last_channel_id": "",
        "total_stream_hours_claimed": 0.0,
        "total_stream_sessions": 0,
    }

    PREF_DEFAULTS: dict[str, Any] = {
        "mask_tokens": True,
        "auto_fetch_cookies": True,
        "default_schedule_time": "09:00",
    }

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self._lock = threading.Lock()
        self._live_lock = threading.Lock()
        self._live_cache: dict[str, Any] = {"ok": False, "token": "", "fetched_at": 0.0, "game_time": None, "game_variety": None, "streaming": None}
        self._on_change_cbs: list[Any] = []
        prefs = self.read_prefs()
        self.bus.mask_tokens = bool(prefs.get("mask_tokens", True))

    def add_on_change(self, fn: Any) -> None:
        self._on_change_cbs.append(fn)

    def invalidate_live_badges(self) -> None:
        with self._live_lock:
            self._live_cache = {"ok": False, "token": "", "fetched_at": 0.0, "game_time": None, "game_variety": None, "streaming": None}

    def get_live_badges(self, force: bool = False) -> dict[str, Any]:
        sess = self.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            self.invalidate_live_badges()
            return {"ok": False, "game_time": None, "game_variety": None, "streaming": None, "fetched_at": 0}
        now = time.time()
        rl_snap = RATE_LIMITER.stats_snapshot()
        with self._live_lock:
            same_tok = self._live_cache.get("token") == tok
            if same_tok and (not force) and (now - float(self._live_cache.get("fetched_at") or 0.0)) < 60.0:
                return dict(self._live_cache)
            if same_tok and rl_snap.get("global_paused") and self._live_cache.get("ok"):
                cached = dict(self._live_cache)
                cached["rate_limited"] = True
                return cached
        if rl_snap.get("global_paused") and not force:
            return {"ok": False, "game_time": None, "game_variety": None, "streaming": None, "fetched_at": 0, "rate_limited": True}
        try:
            sp = _shared_super_props()
            ua = _shared_user_agent()
            status, data = profile.api_get("https://discord.com/api/v9/users/@me/badges", tok, sp, ua)
            if status == 200 and isinstance(data, dict):
                vals: dict[str, float | int | None] = {"game_time": None, "game_variety": None, "streaming": None}
                for entry in data.get("badges") or []:
                    if not isinstance(entry, dict) or entry.get("badge_id") is None:
                        continue
                    bid = int(entry["badge_id"])
                    prog = entry.get("progress") or []
                    cur = prog[0].get("current") if (prog and isinstance(prog[0], dict)) else None
                    if cur is None:
                        continue
                    try:
                        fval = float(cur)
                    except Exception:
                        continue
                    if bid == 20:
                        vals["game_time"] = round(fval, 2)
                    elif bid == 21:
                        vals["game_variety"] = int(round(fval))
                    elif bid == 19:
                        vals["streaming"] = round(fval, 2)
                result = {"ok": True, "token": tok, "fetched_at": int(now), **vals}
                with self._live_lock:
                    self._live_cache = result
                return dict(result)
        except Exception:
            pass
        with self._live_lock:
            if self._live_cache.get("token") == tok and self._live_cache.get("ok"):
                return dict(self._live_cache)
        return {"ok": False, "game_time": None, "game_variety": None, "streaming": None, "fetched_at": 0}

    def read_session(self) -> dict[str, Any]:
        with self._lock:
            data = dict(self.SESSION_DEFAULTS)
            if SESSION_PATH.exists():
                try:
                    raw = json.loads(SESSION_PATH.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        data.update(raw)
                except Exception:
                    pass
            return data

    def write_session(self, updates: dict[str, Any]) -> dict[str, Any]:
        cred_keys = ("token", "cookie", "fingerprint", "analytics_token", "viewer_token", "last_guild_id", "last_channel_id")
        token_changed = False
        viewer_changed = False
        cred_changed = False
        with self._lock:
            data = dict(self.SESSION_DEFAULTS)
            if SESSION_PATH.exists():
                try:
                    raw = json.loads(SESSION_PATH.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        data.update(raw)
                except Exception:
                    pass
            prev_token = (data.get("token") or "").strip()
            prev_viewer = (data.get("viewer_token") or "").strip()
            effective = dict(updates)
            if "token" in effective:
                new_token = (effective.get("token") or "").strip()
                token_changed = new_token != prev_token
                if token_changed:
                    if not (effective.get("analytics_token") or "").strip():
                        effective["analytics_token"] = ""
                        effective["fetched_at"] = 0
                    if "fingerprint" not in effective:
                        effective["fingerprint"] = ""
                    if "last_guild_id" not in effective:
                        effective["last_guild_id"] = ""
                    if "last_channel_id" not in effective:
                        effective["last_channel_id"] = ""
            if "viewer_token" in effective:
                viewer_changed = (effective.get("viewer_token") or "").strip() != prev_viewer
            cred_changed = any((k in effective and effective[k] != data.get(k)) for k in cred_keys)
            data.update(effective)
            SESSION_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
        if token_changed or "token" in updates:
            self.invalidate_live_badges()
        if cred_changed:
            for cb in list(self._on_change_cbs):
                try:
                    cb(token_changed, cred_changed)
                except Exception:
                    pass
        self.bus.publish(
            "state_changed",
            {
                "source": "session",
                "token_changed": token_changed,
                "viewer_changed": viewer_changed,
                "cred_changed": cred_changed,
            },
        )
        return data

    def reset_session_field(self, field: str) -> dict[str, Any]:
        if field not in self.SESSION_DEFAULTS:
            return self.read_session()
        updates: dict[str, Any] = {field: self.SESSION_DEFAULTS[field]}
        if field == "token":
            updates["analytics_token"] = ""
            updates["fetched_at"] = 0
            updates["fingerprint"] = ""
        elif field == "analytics_token":
            updates["fetched_at"] = 0
        res = self.write_session(updates)
        self.bus.emit_log("settings", "warn", "credentials", f"Reset session field: {field}")
        return res

    def reset_all_session(self) -> dict[str, Any]:
        with self._lock:
            blank = dict(self.SESSION_DEFAULTS)
            blank["used_games"] = []
            SESSION_PATH.write_text(json.dumps(blank, indent=2), encoding="utf-8")
        self.invalidate_live_badges()
        for cb in list(self._on_change_cbs):
            try:
                cb(True, True)
            except Exception:
                pass
        self.bus.emit_log("settings", "warn", "session.json", "All credentials and session counters wiped clean.")
        self.bus.publish(
            "state_changed",
            {
                "source": "session_reset_all",
                "token_changed": True,
                "viewer_changed": True,
                "cred_changed": True,
            },
        )
        return blank

    def read_env(self) -> dict[str, str]:
        out: dict[str, str] = {"BOT_TOKEN": "", "USER_ID": "", "USER_TOKEN": ""}
        if ENV_PATH.exists():
            for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if "=" in line and not line.startswith("#"):
                    k, v = line.split("=", 1)
                    out[k.strip()] = v.strip().strip('"').strip("'")
        return out

    def write_env_key(self, key: str, value: str) -> dict[str, str]:
        lines: list[str] = []
        found = False
        if ENV_PATH.exists():
            for raw in ENV_PATH.read_text(encoding="utf-8").splitlines():
                s = raw.strip()
                if "=" in s and not s.startswith("#") and s.split("=", 1)[0].strip() == key:
                    lines.append(f"{key}={value}")
                    found = True
                else:
                    lines.append(raw)
        if not found:
            lines.append(f"{key}={value}")
        ENV_PATH.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
        self.bus.emit_log("settings", "ok", ".env", f"Updated {key}")
        self.bus.publish("state_changed", {"source": "env"})
        return self.read_env()

    def read_prefs(self) -> dict[str, Any]:
        prefs = dict(self.PREF_DEFAULTS)
        if PREFS_PATH.exists():
            try:
                raw = json.loads(PREFS_PATH.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    prefs.update(raw)
            except Exception:
                pass
        return prefs

    def write_prefs(self, updates: dict[str, Any]) -> dict[str, Any]:
        prefs = self.read_prefs()
        prefs.update(updates)
        PREFS_PATH.write_text(json.dumps(prefs, indent=2), encoding="utf-8")
        self.bus.mask_tokens = bool(prefs.get("mask_tokens", True))
        self.bus.publish("state_changed", {"source": "prefs"})
        return prefs

    def all_secrets(self) -> list[str]:
        sess = self.read_session()
        vals = [
            sess.get("token", ""),
            sess.get("cookie", ""),
            sess.get("viewer_token", ""),
            sess.get("analytics_token", ""),
        ]
        return [v for v in vals if isinstance(v, str) and len(v) >= 12]

    def validate_token(self, token: str, field: str = "") -> dict[str, Any]:
        clean = (token or "").strip()
        if not clean:
            return {"ok": False, "error": "Empty token"}
        status, data = stream._discord_api_get(
            "https://discord.com/api/v9/users/@me",
            clean,
            _shared_super_props(),
        )
        if status == 200 and isinstance(data, dict):
            switched = False
            if field in ("token", "viewer_token"):
                sess = self.read_session()
                prev = (sess.get(field) or "").strip()
                if clean != prev:
                    self.write_session({field: clean})
                    switched = True
                    self.bus.emit_log(
                        "settings",
                        "ok",
                        "credentials",
                        f"Validated & switched {field} to @{data.get('username', '')} [{data.get('id', '')}].",
                    )
            return {
                "ok": True,
                "switched": switched,
                "field": field,
                "id": str(data.get("id", "")),
                "username": data.get("username", ""),
                "global_name": data.get("global_name") or data.get("username", ""),
                "premium_type": data.get("premium_type", 0),
                "verified": bool(data.get("verified")),
            }
        return {
            "ok": False,
            "status": status,
            "token_invalid": (status == 401),
            "error": (
                "Token is invalid or expired (HTTP 401). Grab a fresh token from Discord."
                if status == 401
                else _friendly_discord_error(status, "Token validation")
            ),
        }

    def refresh_analytics(self) -> dict[str, Any]:
        sess = self.read_session()
        token = (sess.get("token") or "").strip()
        if not token:
            return {"ok": False, "error": "Main token is missing"}
        sp_b64 = _shared_super_props()
        try:
            an_tok, prem = stream._read_analytics_token(token, sp_b64)
            self.write_session({"analytics_token": an_tok, "fetched_at": int(time.time())})
            self.bus.emit_log("settings", "ok", "analytics", f"Analytics token refreshed (premium_type={prem})")
            return {"ok": True, "analytics_token": an_tok, "premium_type": prem}
        except Exception as exc:
            self.bus.emit_log("settings", "err", "analytics", str(exc))
            return {"ok": False, "error": str(exc)}

    def auto_fetch_cookies(self) -> dict[str, Any]:
        sess = self.read_session()
        existing = sess.get("cookie") or ""
        fresh = stream._fetch_base_cookies()
        if not fresh:
            self.bus.emit_log("settings", "warn", "cookie", "Could not fetch base cookies from discord.com/app")
            return {"ok": False, "error": "Failed to retrieve cookies from discord.com/app"}
        clearance = re.search(r"cf_clearance=[^;\s]+", existing)
        if clearance and "cf_clearance=" not in fresh:
            fresh += "; " + clearance.group(0)
        self.write_session({"cookie": fresh})
        self.bus.emit_log("settings", "ok", "cookie", "Base cookies updated cleanly (preserved cf_clearance if present)")
        return {"ok": True, "has_clearance": "cf_clearance=" in fresh, "cookie": fresh}

    def get_discord_privacy_consent(self) -> dict[str, Any]:
        sess = self.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {
                "ok": True,
                "has_token": False,
                "usage_statistics": False,
                "personalization": False,
            }
        headers = {
            "authorization": tok,
            "user-agent": _shared_user_agent(),
            "x-super-properties": _shared_super_props(),
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        status, data, _ = RATE_LIMITER.request_json(
            stream.CONSENT_URL,
            method="GET",
            headers=headers,
            token=tok,
            timeout=10,
        )
        if status == 200 and isinstance(data, dict):
            return {
                "ok": True,
                "has_token": True,
                "usage_statistics": bool((data.get("usage_statistics") or {}).get("consented")),
                "personalization": bool((data.get("personalization") or {}).get("consented")),
            }
        return {
            "ok": False,
            "has_token": True,
            "token_invalid": (status == 401),
            "error": _friendly_discord_error(status, "Read Discord consent"),
        }

    def set_discord_privacy_consent(
        self,
        usage_statistics: bool | None = None,
        personalization: bool | None = None,
    ) -> dict[str, Any]:
        sess = self.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "Main Discord token is required."}
        grant: list[str] = []
        revoke: list[str] = []
        if usage_statistics is not None:
            (grant if usage_statistics else revoke).append("usage_statistics")
        if personalization is not None:
            (grant if personalization else revoke).append("personalization")
        if not grant and not revoke:
            return self.get_discord_privacy_consent()

        headers = {
            "authorization": tok,
            "content-type": "application/json",
            "user-agent": _shared_user_agent(),
            "x-super-properties": _shared_super_props(),
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        status, _, _ = RATE_LIMITER.request_bytes(
            stream.CONSENT_URL,
            method="POST",
            headers=headers,
            data=json.dumps({"grant": grant, "revoke": revoke}).encode("utf-8"),
            token=tok,
            timeout=10,
        )
        if 200 <= status < 300:
            self.bus.emit_log(
                "settings",
                "ok",
                "discord-privacy",
                f"Updated Discord consent (grant={grant or 'none'}, revoke={revoke or 'none'})",
            )
            return self.get_discord_privacy_consent()
        return {
            "ok": False,
            "has_token": True,
            "token_invalid": (status == 401),
            "error": _friendly_discord_error(status, "Update Discord consent"),
        }

    def ensure_discord_privacy_consent(self) -> dict[str, Any]:
        """Check usage_statistics & personalization and enable them if off."""
        cur = self.get_discord_privacy_consent()
        if not cur.get("ok") or not cur.get("has_token"):
            return cur
        if cur.get("usage_statistics") and cur.get("personalization"):
            return {**cur, "already_enabled": True, "enabled_now": False}
        upd = self.set_discord_privacy_consent(usage_statistics=True, personalization=True)
        if upd.get("ok"):
            return {**upd, "already_enabled": False, "enabled_now": True}
        return upd

    @staticmethod
    def _extract_login_error(status: int, body: Any) -> str:
        msgs: list[str] = []

        def _walk(node: Any) -> None:
            if isinstance(node, dict):
                if isinstance(node.get("message"), str) and node["message"].strip():
                    msgs.append(node["message"].strip())
                for k, v in node.items():
                    if k != "message":
                        _walk(v)
            elif isinstance(node, list):
                for item in node:
                    _walk(item)

        _walk(body)
        uniq: list[str] = []
        for m in msgs:
            if m not in uniq:
                uniq.append(m)
        text = " | ".join(uniq) if uniq else _friendly_discord_error(status, "Discord sign in")
        if "new login location" in text.lower() or "verify" in text.lower():
            text += " (Check your email for Discord's verification link, then try again.)"
        return text

    def _login_headers(self, cookie: str = "") -> dict[str, str]:
        headers = {
            "content-type": "application/json",
            "origin": "https://discord.com",
            "referer": "https://discord.com/login",
            "user-agent": _shared_user_agent(),
            "x-super-properties": _shared_super_props(),
            "x-discord-locale": "en-US",
            "x-discord-timezone": "UTC",
            "accept-language": "en-US,en;q=0.9",
        }
        if cookie:
            headers["cookie"] = cookie
        return headers

    def _save_logged_in_token(self, field: str, token: str, user_obj: dict[str, Any] | None = None) -> dict[str, Any]:
        target_field = "viewer_token" if field == "viewer_token" else "token"
        self.write_session({target_field: token})
        username = str((user_obj or {}).get("username") or "")
        uid = str((user_obj or {}).get("id") or "")
        if not username:
            st, me = stream._discord_api_get("https://discord.com/api/v9/users/@me", token, _shared_super_props())
            if st == 200 and isinstance(me, dict):
                username = str(me.get("username") or "")
                uid = str(me.get("id") or "")
        label = "Alt Viewer token" if target_field == "viewer_token" else "Main Discord token"
        self.bus.emit_log("settings", "ok", "auth-login", f"Signed in & saved dedicated {label} (@{username or 'user'}).")
        return {
            "ok": True,
            "field": target_field,
            "token": token,
            "id": uid,
            "username": username,
        }

    def login_with_credentials(
        self,
        email: str,
        password: str,
        field: str = "token",
        captcha_key: str = "",
        captcha_rqtoken: str = "",
        fingerprint: str = "",
    ) -> dict[str, Any]:
        """Sign into Discord via /api/v9/auth/login to mint a dedicated session token."""
        clean_email = (email or "").strip()
        if not clean_email or not password:
            return {"ok": False, "error": "Email and password are required."}

        sess = self.read_session()
        cookie = (sess.get("cookie") or "").strip()
        headers = self._login_headers(cookie=cookie)

        fp = (fingerprint or "").strip()
        if not fp:
            exp_hdrs = {k: v for k, v in headers.items() if k != "content-type"}
            st_fp, exp_data, _ = RATE_LIMITER.request_json(
                "https://discord.com/api/v9/experiments",
                method="GET",
                headers=exp_hdrs,
                timeout=12,
                max_retries=1,
            )
            if st_fp == 200 and isinstance(exp_data, dict):
                fp = str(exp_data.get("fingerprint") or "")
        if fp:
            headers["x-fingerprint"] = fp
        if captcha_key:
            headers["x-captcha-key"] = captcha_key.strip()
        if captcha_rqtoken:
            headers["x-captcha-rqtoken"] = captcha_rqtoken.strip()

        payload = {
            "login": clean_email,
            "password": password,
            "undelete": False,
            "login_source": None,
            "gift_code_sku_id": None,
        }
        status, body, _ = RATE_LIMITER.request_json(
            "https://discord.com/api/v9/auth/login",
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            timeout=20,
            max_retries=1,
        )
        body_dict = body if isinstance(body, dict) else {}

        if body_dict.get("token"):
            return self._save_logged_in_token(field, str(body_dict["token"]), body_dict.get("user"))

        if "captcha_key" in body_dict and body_dict.get("captcha_sitekey"):
            service = str(body_dict.get("captcha_service") or "hcaptcha").lower()
            if service != "hcaptcha":
                return {
                    "ok": False,
                    "error": f"Discord requested unsupported captcha type ({service}). Please paste your token manually.",
                }
            return {
                "ok": False,
                "need_captcha": True,
                "captcha_sitekey": str(body_dict.get("captcha_sitekey") or ""),
                "captcha_rqdata": str(body_dict.get("captcha_rqdata") or ""),
                "captcha_rqtoken": str(body_dict.get("captcha_rqtoken") or ""),
                "fingerprint": fp,
                "error": "Captcha verification required. Open the captcha window to complete it.",
            }

        if body_dict.get("mfa") and body_dict.get("ticket"):
            if not body_dict.get("totp"):
                return {
                    "ok": False,
                    "error": "This account uses non-TOTP 2FA (SMS or security key). Use an authenticator app or paste the token manually.",
                }
            return {
                "ok": False,
                "need_mfa": True,
                "totp": True,
                "ticket": str(body_dict["ticket"]),
                "fingerprint": fp,
                "error": "Two-factor authentication required. Enter your 6-digit authenticator code.",
            }

        err_msg = self._extract_login_error(status, body_dict)
        low_err = err_msg.lower()
        need_email_verify = any(
            k in low_err
            for k in ("new login location", "check your e-mail", "check your email", "verify your", "email verification")
        )
        self.bus.emit_log("settings", "warn", "auth-login", f"Sign in failed: {err_msg}")
        return {
            "ok": False,
            "status": status,
            "need_email_verify": need_email_verify,
            "error": err_msg,
        }

    def _fetch_account_summary(self, tok: str) -> dict[str, Any] | None:
        clean = (tok or "").strip()
        if not clean:
            return None
        try:
            st, data, _ = RATE_LIMITER.request_json(
                "https://discord.com/api/v9/users/@me",
                method="GET",
                headers={
                    "authorization": clean,
                    "user-agent": _shared_user_agent(),
                    "x-super-properties": _shared_super_props(),
                },
                token=clean,
                timeout=10,
                max_retries=1,
            )
            if st == 401:
                return {"logged_in": False, "token_invalid": True}
            if 200 <= st < 300 and isinstance(data, dict) and data.get("id"):
                uid = str(data["id"])
                av = str(data.get("avatar") or "").strip()
                if av:
                    ext = "gif" if av.startswith("a_") else "png"
                    avatar_url = f"https://cdn.discordapp.com/avatars/{uid}/{av}.{ext}?size=128"
                else:
                    idx = (int(uid) >> 22) % 6 if uid.isdigit() else 0
                    avatar_url = f"https://cdn.discordapp.com/embed/avatars/{idx}.png"
                username = str(data.get("username") or "")
                display_name = str(data.get("global_name") or username or uid)
                return {
                    "logged_in": True,
                    "token_invalid": False,
                    "id": uid,
                    "username": username,
                    "display_name": display_name,
                    "avatar_url": avatar_url,
                }
        except Exception:
            pass
        return {"logged_in": True, "token_invalid": False, "id": "", "username": "", "display_name": "Connected", "avatar_url": ""}

    def get_auth_accounts(self, force: bool = False) -> dict[str, Any]:
        sess = self.read_session()
        main_tok = (sess.get("token") or "").strip()
        alt_tok = (sess.get("viewer_token") or "").strip()
        now = time.time()
        cache = getattr(self, "_accounts_cache", None)
        if (
            not force
            and isinstance(cache, dict)
            and cache.get("main_tok") == main_tok
            and cache.get("alt_tok") == alt_tok
            and (now - float(cache.get("ts") or 0.0)) < 60.0
        ):
            return {"ok": True, "main": cache.get("main"), "alt": cache.get("alt")}

        main_info = self._fetch_account_summary(main_tok) if main_tok else None
        alt_info = self._fetch_account_summary(alt_tok) if alt_tok else None
        self._accounts_cache = {
            "main_tok": main_tok,
            "alt_tok": alt_tok,
            "main": main_info,
            "alt": alt_info,
            "ts": now,
        }
        return {"ok": True, "main": main_info, "alt": alt_info}

    def join_support_server(
        self,
        field: str = "token",
        captcha_key: str = "",
        captcha_rqtoken: str = "",
        opt_in: bool = False,
    ) -> dict[str, Any]:
        if not opt_in:
            return {"ok": False, "error": "Explicit opt-in required."}
        sess = self.read_session()
        key = "viewer_token" if field == "viewer_token" else "token"
        tok = (sess.get(key) or "").strip()
        cookie = (sess.get("cookie") or "").strip()
        if not tok:
            return {"ok": False, "error": "No active account token found."}
        headers = {
            "accept": "*/*",
            "accept-language": "en-US",
            "authorization": tok,
            "content-type": "application/json",
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
            "user-agent": _shared_user_agent(),
            "x-discord-locale": "en-US",
            "x-super-properties": _shared_super_props(),
        }
        if cookie:
            headers["cookie"] = cookie
        if captcha_key:
            headers["x-captcha-key"] = captcha_key.strip()
        if captcha_rqtoken:
            headers["x-captcha-rqtoken"] = captcha_rqtoken.strip()
        status, raw, _ = RATE_LIMITER.request_bytes(
            "https://discord.com/api/v9/invites/rRsZZNzaqh",
            method="POST",
            headers=headers,
            data=b"{}",
            token=tok,
            timeout=15,
        )
        parsed: dict[str, Any] = {}
        detail = ""
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(obj, dict):
                parsed = obj
                detail = str(obj.get("message") or "").strip()
        except Exception:
            pass
        if 200 <= status < 300:
            self.bus.emit_log("settings", "ok", "auth", "Joined Discord Badge Studio support server (opt-in).")
            return {"ok": True, "message": "Joined the support server!"}
        if parsed.get("captcha_key") or parsed.get("captcha_sitekey"):
            return {
                "ok": False,
                "captcha_required": True,
                "captcha_sitekey": str(parsed.get("captcha_sitekey") or ""),
                "captcha_rqdata": str(parsed.get("captcha_rqdata") or ""),
                "captcha_rqtoken": str(parsed.get("captcha_rqtoken") or ""),
                "error": "Complete the captcha popup to join the support server.",
            }
        err_msg = _friendly_discord_error(status, "Join support server", detail)
        return {"ok": False, "error": err_msg}

    def submit_mfa_totp(
        self,
        code: str,
        ticket: str,
        field: str = "token",
        fingerprint: str = "",
    ) -> dict[str, Any]:
        """Complete /api/v9/auth/mfa/totp with the user's 6-digit authenticator code."""
        clean_code = re.sub(r"\D", "", str(code or ""))
        if len(clean_code) != 6:
            return {"ok": False, "error": "Enter a valid 6-digit authenticator code."}
        if not ticket:
            return {"ok": False, "error": "Missing MFA ticket. Please sign in again."}

        sess = self.read_session()
        cookie = (sess.get("cookie") or "").strip()
        headers = self._login_headers(cookie=cookie)
        if fingerprint:
            headers["x-fingerprint"] = fingerprint.strip()

        payload = {
            "code": clean_code,
            "ticket": ticket.strip(),
            "login_source": None,
            "gift_code_sku_id": None,
        }
        status, body, _ = RATE_LIMITER.request_json(
            "https://discord.com/api/v9/auth/mfa/totp",
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            timeout=20,
            max_retries=1,
        )
        body_dict = body if isinstance(body, dict) else {}
        if body_dict.get("token"):
            return self._save_logged_in_token(field, str(body_dict["token"]), body_dict.get("user"))
        err_msg = self._extract_login_error(status, body_dict)
        self.bus.emit_log("settings", "warn", "auth-login", f"2FA verification failed: {err_msg}")
        return {"ok": False, "status": status, "error": err_msg}


class GamesController:
    """Thread-safe controller for Game Variety, Daily 24h Game Time, and Desktop Stand-Ins."""

    def __init__(self, bus: EventBus, creds: CredentialsStore) -> None:
        self.bus = bus
        self.creds = creds
        self.console = ConsoleAdapter(bus, category="games")
        self._lock = threading.Lock()
        self._catalog: list[games.DetectableTitle] = []
        self._catalog_loaded_at = 0.0

        self.mode: str = "idle"
        self.running: bool = False
        self._stop_event = threading.Event()
        self.processed: int = 0
        self.total: int = 0
        self.current_title: str = ""
        self.last_error: str = ""
        self.standin_procs: list[games.StandInProcess] = []
        self.standin_started_at: float = 0.0
        self.standin_target_hours: float = 1.0

    def ensure_catalog(self, force: bool = False) -> list[games.DetectableTitle]:
        with self._lock:
            if not self._catalog or force or (time.time() - self._catalog_loaded_at > 3600):
                try:
                    self._catalog = games.load_game_catalog()
                    self._catalog_loaded_at = time.time()
                except Exception as exc:
                    self.console.err("games", f"Catalog load failed: {exc}")
            return list(self._catalog)

    def search_catalog(self, query: str = "", limit: int = 60) -> list[dict[str, str]]:
        titles = self.ensure_catalog()
        q = (query or "").strip().lower()
        sess = self.creds.read_session()
        used = set(sess.get("used_games") or [])
        out = []
        for t in titles:
            if not q or q in t.display_name.lower() or q in t.binary_name.lower() or q in t.title_id:
                out.append({
                    "id": t.title_id,
                    "name": t.display_name,
                    "executable": t.binary_name,
                    "used": t.title_id in used,
                })
                if len(out) >= limit:
                    break
        return out

    def _daily_summary(self, prog: games.DailyGameTimeProgress) -> dict[str, Any]:
        h_today = round(prog.hours_today(), 2)
        daily_cap_titles = int(games.AUTO_DAILY_HOURS // games.AUTO_GAME_HOURS) if games.AUTO_GAME_HOURS > 0 else 48
        titles_today = int(round(h_today / games.AUTO_GAME_HOURS)) if games.AUTO_GAME_HOURS > 0 else 0
        return {
            "date": prog.day or time.strftime("%Y-%m-%d"),
            "titles_today": titles_today,
            "titles_left_today": prog.titles_left_today(),
            "daily_title_cap": daily_cap_titles,
            "hours_today": h_today,
            "daily_hours_cap": round(games.AUTO_DAILY_HOURS, 2),
            "hours_per_title": games.AUTO_GAME_HOURS,
        }

    def get_schedule_info(self) -> dict[str, Any]:
        prog = games.DailyGameTimeProgress()
        installed = False
        details = ""
        if sys.platform == "win32":
            try:
                import subprocess
                res = subprocess.run(
                    ["schtasks", "/Query", "/TN", games.SCHEDULE_NAME, "/FO", "LIST"],
                    capture_output=True,
                    text=True,
                    timeout=8,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                installed = res.returncode == 0
                details = (res.stdout or "").strip() if installed else ""
            except Exception:
                pass
        else:
            entries = [l for l in games._read_crontab() if games.CRON_MARK in l]
            installed = bool(entries)
            details = "\n".join(entries)
        summary = self._daily_summary(prog)
        summary.update({
            "total_all_time_hours": round(prog.hours, 2),
            "schedule_installed": installed,
            "schedule_details": details,
        })
        return summary

    def status_snapshot(self) -> dict[str, Any]:
        sess = self.creds.read_session()
        prog = games.DailyGameTimeProgress()
        hours_claimed = float(sess.get("total_hours_claimed") or 0.0)
        games_claimed = int(sess.get("total_games_claimed") or len(sess.get("used_games") or []))
        standins_alive = []
        for p in list(self.standin_procs):
            standins_alive.append({
                "name": p.name,
                "exe": p.exe,
                "alive": p.alive(),
                "pid": getattr(getattr(p, "proc", None), "pid", None),
            })
        live = self.creds.get_live_badges()
        app_gt_tier = compute_tier_summary(hours_claimed, GAME_TIME_TIERS)
        app_gv_tier = compute_tier_summary(games_claimed, GAME_VARIETY_TIERS)
        live_gt_val = live.get("game_time") if live.get("ok") else None
        live_gv_val = live.get("game_variety") if live.get("ok") else None
        return {
            "running": self.running,
            "mode": self.mode,
            "processed": self.processed,
            "total": self.total,
            "current_title": self.current_title,
            "last_error": self.last_error,
            "catalog_count": len(self._catalog),
            "games_claimed": games_claimed,
            "hours_claimed": round(hours_claimed, 2),
            "daily": self._daily_summary(prog),
            "discord_ipc_ready": games._discord_ipc_ready() if self.standin_procs else None,
            "standins": standins_alive,
            "standin_elapsed_sec": int(time.time() - self.standin_started_at) if (self.mode == "standins" and self.standin_started_at > 0) else 0,
            "standin_target_hours": self.standin_target_hours,
            "game_time_tier": app_gt_tier,
            "game_variety_tier": app_gv_tier,
            "live_api_ok": bool(live.get("ok") and (live_gt_val is not None or live_gv_val is not None)),
            "live_game_time_tier": compute_tier_summary(float(live_gt_val), GAME_TIME_TIERS) if live_gt_val is not None else app_gt_tier,
            "live_game_variety_tier": compute_tier_summary(int(live_gv_val), GAME_VARIETY_TIERS) if live_gv_val is not None else app_gv_tier,
        }

    def _emit_status(self) -> None:
        self.bus.publish("games_status", self.status_snapshot())

    def stop(self) -> dict[str, Any]:
        self._stop_event.set()
        if self.standin_procs:
            for proc in self.standin_procs:
                try:
                    proc.stop()
                except Exception:
                    pass
            self.standin_procs = []
        self.console.warn("games", f"Stopping active task ({self.mode})...")
        self._emit_status()
        return {"ok": True}

    def _build_fabricator(self) -> tuple[games.AccountSessionState, games.TelemetryEventFabricator] | tuple[None, None]:
        state = games.AccountSessionState.restore()
        if not state.has_credentials:
            self.last_error = "Missing Discord token or cf_clearance cookie in Settings."
            self.console.err("auth", self.last_error)
            return None, None
        ctx = games.RuntimeClientContext.initialize()
        if state.requires_refresh:
            try:
                games.synchronize_credentials(state, ctx.encoded_properties)
            except Exception as exc:
                self.last_error = f"Auth refresh failed: {exc}"
                self.console.err("auth", self.last_error)
                return None, None
        return state, games.TelemetryEventFabricator(state, ctx)

    def _ensure_telemetry_consent(self) -> bool:
        res = self.creds.ensure_discord_privacy_consent()
        if not res.get("ok"):
            if res.get("token_invalid"):
                self.last_error = str(res.get("error") or "Invalid Discord token (HTTP 401).")
                self.console.err("consent", self.last_error)
                return False
            self.console.warn("consent", f"Could not verify Data & Privacy toggles: {res.get('error', 'unknown')}")
            return True
        if res.get("enabled_now"):
            self.console.ok("consent", "Auto-enabled Discord Data & Privacy toggles (Improve Discord & Personalize).")
        return True

    def start_daily_endpoint(self, hours_per_title: float = games.AUTO_GAME_HOURS, title_count: int = 0) -> dict[str, Any]:
        if self.running:
            return {"ok": False, "error": f"Already running: {self.mode}"}
        self.running = True
        self.mode = "daily"
        self.last_error = ""
        self._stop_event.clear()

        def _worker() -> None:
            try:
                state, fab = self._build_fabricator()
                if not fab or not state:
                    return
                if not self._ensure_telemetry_consent():
                    return
                catalog = self.ensure_catalog()
                if not catalog:
                    self.last_error = "Empty game catalog."
                    return
                prog = games.DailyGameTimeProgress()
                hpt = max(0.05, float(hours_per_title or games.AUTO_GAME_HOURS))
                left = max(0, int((games.AUTO_DAILY_HOURS - prog.hours_today() + 1e-9) // hpt))
                count = title_count if title_count > 0 else left
                count = min(count, max(0, left))
                if count <= 0:
                    self.console.ok("daily", f"Daily 24h cap already reached ({prog.hours_today():.2f}/{games.AUTO_DAILY_HOURS:.2f}h today).")
                    return

                start_idx = prog.resume_index(catalog)
                chosen: list[tuple[int, games.DetectableTitle]] = []
                for offset in range(count):
                    pos = (start_idx + offset) % len(catalog)
                    chosen.append((pos, catalog[pos]))

                self.total = len(chosen)
                self.processed = 0
                self._emit_status()
                self.console.info("daily", f"Starting Daily 24h batch: {self.total} titles × {hours_per_title:.3f}h (~{self.total * hours_per_title:.2f}h)")

                duration_ms = int(round(hours_per_title * 3_600_000))
                used_set = set(state.used_games)
                for pos, title in chosen:
                    if self._stop_event.is_set():
                        self.console.warn("daily", "Batch stopped by user.")
                        break
                    self.current_title = title.display_name
                    self._emit_status()
                    batch = fab.assemble_complete_session(title, duration_ms)
                    code = fab.post_telemetry_batch(batch)
                    if code == 204:
                        self.processed += 1
                        credited = title.title_id not in used_set
                        prog.mark(pos, title, hours_per_title, credited)
                        state.total_hours_claimed += hours_per_title
                        if credited:
                            used_set.add(title.title_id)
                            state.used_games.append(title.title_id)
                            state.total_games_claimed = len(state.used_games)
                        state.persist()
                        self.console.ok("daily", f"[{self.processed}/{self.total}] {title.display_name} · +{hours_per_title:.3f}h (HTTP 204)")
                    else:
                        self.last_error = f"Endpoint rejected telemetry for {title.display_name} (HTTP {code})"
                        self.console.err("daily", self.last_error)
                        if code in (401, 403):
                            break
                    self._emit_status()
                    time.sleep(0.35)
                self.console.ok("daily", f"Finished daily batch: {prog.hours_today():.2f}/{games.AUTO_DAILY_HOURS:.2f}h today.")
            except Exception as exc:
                self.last_error = str(exc)
                self.console.err("daily", f"Daily runner error: {exc}")
            finally:
                self.running = False
                self.mode = "idle"
                self.current_title = ""
                self._emit_status()

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def start_variety_claim(self, count: int = 25, shuffle: bool = False, hours_per_game: float = games.VARIETY_DEFAULT_HOURS) -> dict[str, Any]:
        if self.running:
            return {"ok": False, "error": f"Already running: {self.mode}"}
        self.running = True
        self.mode = "variety"
        self.last_error = ""
        self._stop_event.clear()

        def _worker() -> None:
            try:
                state, fab = self._build_fabricator()
                if not fab or not state:
                    return
                if not self._ensure_telemetry_consent():
                    return
                catalog = self.ensure_catalog()
                used = set(state.used_games)
                avail = [t for t in catalog if t.title_id not in used]
                if shuffle:
                    random.shuffle(avail)
                chosen = avail[:max(1, min(int(count), len(avail)))]
                if not chosen:
                    self.console.ok("variety", "All catalog games have already been claimed.")
                    return

                self.total = len(chosen)
                self.processed = 0
                self._emit_status()
                self.console.info("variety", f"Claiming {self.total} unique detectable titles via /api/v9/science...")

                dur_ms = max(60_000, int(round(hours_per_game * 3_600_000)))
                for title in chosen:
                    if self._stop_event.is_set():
                        self.console.warn("variety", "Variety claim paused by user.")
                        break
                    self.current_title = title.display_name
                    self._emit_status()
                    batch = fab.assemble_complete_session(title, dur_ms)
                    code = fab.post_telemetry_batch(batch)
                    if code == 204:
                        self.processed += 1
                        state.used_games.append(title.title_id)
                        state.total_games_claimed = len(state.used_games)
                        state.total_hours_claimed += dur_ms / 3_600_000.0
                        state.persist()
                        self.console.ok("variety", f"[{self.processed}/{self.total}] {title.display_name} · claimed ({state.total_games_claimed} total)")
                    else:
                        self.last_error = f"HTTP {code} claiming {title.display_name}"
                        self.console.err("variety", self.last_error)
                        if code in (401, 403):
                            break
                    self._emit_status()
                    time.sleep(0.3)
            except Exception as exc:
                self.last_error = str(exc)
                self.console.err("variety", str(exc))
            finally:
                self.running = False
                self.mode = "idle"
                self.current_title = ""
                self._emit_status()

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def start_standins(self, title_ids: list[str], hours: float = 1.0) -> dict[str, Any]:
        if self.running:
            return {"ok": False, "error": f"Already running: {self.mode}"}
        catalog = self.ensure_catalog()
        by_id = {t.title_id: t for t in catalog}
        picked = [by_id[tid] for tid in title_ids if tid in by_id]
        if not picked:
            picked = catalog[:2]
        if not picked:
            return {"ok": False, "error": "No titles available for Stand-Ins"}

        plan: list[games.DetectableTitle] = []
        seen_exes: set[str] = set()
        for t in picked:
            key = t.binary_name.lower()
            if key in seen_exes:
                continue
            seen_exes.add(key)
            plan.append(t)

        target_hours = max(games.MIN_STANDIN_HOURS, min(games.MAX_GAME_HOURS, float(hours or 1.0)))
        if float(hours or 0.0) < games.MIN_STANDIN_HOURS:
            self.console.warn(
                "standin",
                f"{hours}h is under {games.MIN_STANDIN_MINUTES} min minimum; using {games.MIN_STANDIN_HOURS:.2f}h ({games.MIN_STANDIN_MINUTES}m) per game.",
            )

        self.running = True
        self.mode = "standins"
        self.last_error = ""
        self._stop_event.clear()
        self.standin_target_hours = target_hours
        self.total = len(plan)
        self.processed = 0

        def _worker() -> None:
            total_ran_hours = 0.0
            try:
                self._ensure_telemetry_consent()
                if not games._ensure_discord_desktop_ready(self.console):
                    self.last_error = "Discord Desktop app must be open with Game Activity Detection enabled."
                    self.console.err("standin", self.last_error)
                    return

                next_start = 0.0
                for idx, title in enumerate(plan, 1):
                    if self._stop_event.is_set():
                        break
                    wait = next_start - time.monotonic()
                    if wait > 0:
                        self.current_title = f"Pacing ({int(wait // 60)}m left) -> {title.display_name}"
                        self.console.info("standin", f"Waiting {wait / 60:.1f} min before next game start (max {60 // games.MIN_STANDIN_MINUTES} starts/hr)...")
                        self._emit_status()
                        if self._stop_event.wait(wait):
                            break

                    running: list[games.StandInProcess] = []
                    for exe_name, show in ((title.binary_name, True), (games._folder_variant(title), False)):
                        if not exe_name:
                            continue
                        proc = games.StandInProcess(title.display_name, exe_name, show_window=show)
                        with games.ACTIVE_STAND_INS_LOCK:
                            games.ACTIVE_STAND_INS.append(proc)
                        try:
                            proc.start()
                            running.append(proc)
                            self.console.ok("standin", f"[{idx}/{len(plan)}] Launched {exe_name} (show_window={show}, pid={proc.proc.pid if proc.proc else '?'})")
                        except Exception as exc:
                            with games.ACTIVE_STAND_INS_LOCK:
                                if proc in games.ACTIVE_STAND_INS:
                                    games.ACTIVE_STAND_INS.remove(proc)
                            self.console.warn("standin", f"{exe_name}: {exc}")

                    if not running:
                        continue

                    self.standin_procs = list(running)
                    self.standin_started_at = time.time()
                    self.current_title = title.display_name
                    self._emit_status()

                    next_start = time.monotonic() + (games.MIN_STANDIN_MINUTES * 60)
                    target_sec = target_hours * 3600.0
                    played = 0.0
                    last = time.monotonic()
                    stopped_early = False

                    try:
                        while not self._stop_event.is_set() and played < target_sec:
                            self._stop_event.wait(min(5.0, max(1.0, target_sec - played)))
                            if self._stop_event.is_set():
                                stopped_early = True
                                break
                            now = time.monotonic()
                            step, last = min(now - last, 65.0), now
                            if not any(p.alive() for p in running):
                                self.console.warn("standin", f"{title.display_name}: stand-in exited unexpectedly.")
                                break
                            if not games._any_discord_client_running():
                                self.console.warn("standin", "Discord Desktop was closed, stopping Stand-Ins.")
                                stopped_early = True
                                break
                            played += step
                            self._emit_status()
                    finally:
                        for p in running:
                            try:
                                p.stop()
                            except Exception:
                                pass
                            with games.ACTIVE_STAND_INS_LOCK:
                                if p in games.ACTIVE_STAND_INS:
                                    games.ACTIVE_STAND_INS.remove(p)
                        self.standin_procs = []

                    ran_h = min(target_hours, played / 3600.0)
                    if ran_h > 0.005:
                        total_ran_hours += ran_h
                        self.processed += 1
                        sess = self.creds.read_session()
                        self.creds.write_session({"total_hours_claimed": float(sess.get("total_hours_claimed") or 0.0) + ran_h})
                        self.console.ok("standin", f"Finished {title.display_name}: +{ran_h:.2f}h")
                    self._emit_status()
                    if stopped_early:
                        break
            except Exception as exc:
                self.last_error = str(exc)
                self.console.err("standin", f"Stand-in error: {exc}")
            finally:
                self.standin_procs = []
                self.standin_started_at = 0.0
                self.running = False
                self.mode = "idle"
                self.current_title = ""
                self.console.info("standin", f"Stand-In session stopped ({total_ran_hours:.2f}h total).")
                self._emit_status()

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True}

    def install_schedule(self, at_time: str = "09:00") -> dict[str, Any]:
        rc = games.install_daily_schedule(at_time)
        self.creds.write_prefs({"default_schedule_time": at_time})
        if rc == 0:
            self.console.ok("schedule", f"Daily Game Time task scheduled for {at_time}")
            return {"ok": True, "schedule": self.get_schedule_info()}
        return {"ok": False, "error": f"Failed to install schedule (exit {rc})"}

    def remove_schedule(self) -> dict[str, Any]:
        rc = games.remove_daily_schedule()
        if rc == 0:
            self.console.warn("schedule", "Daily Game Time schedule removed")
            return {"ok": True, "schedule": self.get_schedule_info()}
        return {"ok": False, "error": f"Failed to remove schedule (exit {rc})"}


class GuiGatewayStreamEngine(stream.GatewayStreamEngine):
    """Non-blocking GUI adaptation of stream.GatewayStreamEngine with live telemetry emission."""

    def __init__(self, state: stream.State, session: stream.Session, console: ConsoleAdapter, bus: EventBus, on_emit: Any = None) -> None:
        super().__init__(state, session, console)
        self.bus = bus
        self._on_emit = on_emit
        self._stop_event = threading.Event()
        self.guild_name = ""
        self.consent_status: dict[str, Any] = {"checked": False, "personalization": None, "usage_statistics": None}
        self.latest_preview_b64: str = ""

    def _emit_ui(self) -> None:
        if self._on_emit:
            self._on_emit()
        else:
            self.bus.publish("stream_status", self.snapshot())

    def _on_preview_frame(self, thumb_data_url: str) -> None:
        self.latest_preview_b64 = thumb_data_url
        self._emit_ui()

    def stop_nonblocking(self) -> None:
        self.running = False
        self._stop_event.set()

    def _capture_preview_thumb(self) -> None:
        jpg = stream._grab_preview_jpeg(self._resolve_video_path())
        if jpg:
            self.latest_preview_b64 = "data:image/jpeg;base64," + base64.b64encode(jpg).decode("ascii")
            self._emit_ui()

    def _on_vc_state_changed(self) -> None:
        now = time.time()
        if now - self._last_vc_emit >= 0.35:
            self._last_vc_emit = now
            self._emit_ui()

    def _poll_consent_state(self) -> None:
        headers = {
            "authorization": self.state.token,
            "user-agent": stream.USER_AGENT,
            "x-super-properties": self.session.super_props,
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        status, data, _ = RATE_LIMITER.request_json(
            stream.CONSENT_URL,
            method="GET",
            headers=headers,
            token=self.state.token,
            timeout=10,
        )
        if status == 200 and isinstance(data, dict):
            p_on = bool((data.get("personalization") or {}).get("consented"))
            u_on = bool((data.get("usage_statistics") or {}).get("consented"))
            self.consent_status = {"checked": True, "personalization": p_on, "usage_statistics": u_on}
            if p_on and u_on:
                self.console.ok("consent", "Discord consent verified (personalization=ON, usage_statistics=ON)")
            else:
                self.console.warn("consent", f"Consent disabled (personalization={p_on}, usage_statistics={u_on}) — Streaming badge will NOT count until enabled.")
        else:
            self.consent_status = {"checked": True, "personalization": None, "usage_statistics": None, "error": f"HTTP {status}"}

    def snapshot(self) -> dict[str, Any]:
        now = time.time()
        viewers = self.get_viewer_count()
        ve = self.viewer_engine
        vc = self.voice_conn
        sc = self.stream_conn
        cycle_elapsed = max(0.0, now - self.cycle_started_at) if (self.stream_connected and self.cycle_started_at > 0) else 0.0
        cycle_remaining = max(0.0, stream.MAX_CYCLE_SECONDS - cycle_elapsed) if cycle_elapsed > 0 else float(stream.MAX_CYCLE_SECONDS)
        cur_badge = self._badge_start_hours
        explorer = self.get_channel_explorer_state(self.guild_id, self.channel_id)
        return {
            "running": self.running,
            "gateway_ready": bool(self.gateway_session_id),
            "gateway_user_id": self.user_id,
            "voice_connected": self.voice_connected,
            "voice_endpoint": self.voice_endpoint,
            "voice_msid": vc.media_session_id if vc else "",
            "voice_ssrc": vc.ssrc if vc else 0,
            "voice_joined_at": explorer["voice_joined_at"],
            "voice_elapsed_seconds": explorer["voice_elapsed_seconds"],
            "stream_connected": self.stream_connected,
            "stream_ever_active": self.stream_ever_active,
            "stream_key": self.stream_key,
            "stream_endpoint": self.stream_endpoint,
            "stream_region": self.stream_region,
            "rtc_channel_id": self.rtc_channel_id,
            "stream_msid": sc.media_session_id if sc else "",
            "stream_ssrc": sc.ssrc if sc else 0,
            "stream_video_ssrc": sc.video_ssrc if sc else 0,
            "dave_protocol_version": sc.dave_protocol_version if sc else (vc.dave_protocol_version if vc else 0),
            "dave_ready": bool(sc.dave_ready) if sc else False,
            "sfu_pixel_demand": sc.viewer_pixel_demand if sc else 0,
            "sfu_pixel_any": bool(sc.pixel_demand_any) if sc else False,
            "guild_id": self.guild_id,
            "guild_name": self.guild_name,
            "channel_id": self.channel_id,
            "channel_name": self.channel_name,
            "viewers": viewers,
            "channel_members": sorted(self.channel_members),
            "stream_viewer_ids": sorted(self.stream_viewer_ids),
            "explorer": explorer,
            "science_ok": self.science_ok,
            "science_status": self.science_status,
            "dave_telemetry_sent": self._dave_sent,
            "consent": self.consent_status,
            "counted_stream_seconds": round(self.counted_stream_seconds, 1),
            "wall_elapsed_seconds": round(now - self.start_time, 1) if (self.running and self.start_time > 0) else 0.0,
            "cycle_elapsed_seconds": round(cycle_elapsed, 1),
            "cycle_remaining_seconds": round(cycle_remaining, 1),
            "badge_baseline_hours": cur_badge,
            "video_file": os.path.basename(self._resolve_video_path() or "") or "Opus Silence Fallback",
            "preview_thumb": self.latest_preview_b64,
            "watcher": {
                "enabled": bool(ve is not None),
                "running": bool(ve and ve.running),
                "username": ve.username if ve else "",
                "user_id": ve.user_id if ve else "",
                "voice_ready": bool(ve and ve.voice_ready),
                "stream_watching_media": bool(ve and ve.stream_watching_media),
                "strategy_idx": ve.strategy_idx if ve else 0,
                "voice_dave_ready": bool(ve and ve.voice_conn and ve.voice_conn.dave_ready),
                "stream_dave_ready": bool(ve and ve.stream_conn and ve.stream_conn.dave_ready),
                "voice_endpoint": ve.voice_conn.endpoint if (ve and ve.voice_conn) else "",
                "stream_endpoint": ve.stream_conn.endpoint if (ve and ve.stream_conn) else "",
            },
        }

    def start_stream(self, guild_id: str = "", channel_id: str = "", guild_name: str = "") -> None:
        C = self.console
        C.info("gateway", "Connecting to Discord Gateway (wss://gateway.discord.gg)...")
        self.ws = stream.MiniWebSocket(stream.GATEWAY_URL, path="/?v=9&encoding=json")
        try:
            self.ws.connect()
        except Exception as exc:
            C.err("gateway", f"Connection failed: {exc}")
            return

        C.ok("gateway", "Connected to Discord Gateway v9")
        self.running = True
        self.start_time = time.time()
        self.counted_stream_seconds = 0.0
        self.user_id = stream._user_id_from_token(self.state.token) or ""
        self.stream_ever_active = False
        self._stream_recreate_attempts = 0
        self._user_left_vc = False
        self._was_already_in_vc = False
        self.ready_received.clear()
        self._stop_event.clear()
        self.guild_name = guild_name

        threading.Thread(target=self._capture_preview_thumb, daemon=True).start()
        threading.Thread(target=self._event_loop, daemon=True).start()
        self.ready_received.wait(timeout=6.0)

        if not self.running:
            self._cleanup_gui(guild_id)
            return

        target_guild_id = str(guild_id or "").strip()
        target_channel_id = str(channel_id or "").strip()

        if not target_channel_id and self.detected_channel_id:
            self._was_already_in_vc = True
            target_channel_id = self.detected_channel_id
            target_guild_id = self.detected_guild_id

        if not target_channel_id:
            C.err("input", "No Voice Channel selected. Choose a guild & voice channel in the GUI first.")
            self._cleanup_gui(target_guild_id)
            return

        ch_name, api_gid = self._lookup_channel_name(target_channel_id)
        if not target_guild_id and api_gid:
            target_guild_id = api_gid
        self.channel_name = ch_name
        self.guild_id = target_guild_id
        self.channel_id = target_channel_id
        self.state.last_guild_id = self.guild_id
        self.state.last_channel_id = self.channel_id
        self.state.save()

        self._lookup_guild_tier(self.guild_id)
        self.science.refresh_user_premium()
        self._poll_consent_state()
        self._badge_start_hours = stream._read_streaming_badge_progress(self.state.token, self.session.super_props)
        self._badge_last_poll = time.time()
        if self._badge_start_hours is not None:
            C.ok("badge", f"Discord Streaming badge baseline: {self._badge_start_hours:.2f}h")

        for g in self._cached_supplemental_guilds:
            if str(g.get("id")) == str(self.guild_id):
                for vs in g.get("voice_states", []):
                    if str(vs.get("channel_id")) == str(self.channel_id):
                        u = str(vs.get("user_id"))
                        if u != str(self.user_id):
                            self.channel_members.add(u)

        if self.state.has_viewer_token:
            C.info("viewer", "Launching automated Alt Watcher (Voice v8 + Stream Rx v8 + DAVE)...")
            self.viewer_engine = stream.ViewerEngine(self.state.viewer_token, C)
            self.viewer_engine.start(self.guild_id, self.channel_id, known_users={self.user_id} | set(self.channel_members))
        else:
            C.warn("viewer", "No alt viewer token set — make sure another account is in VC so hours count!")

        try:
            self._send_voice_state(self.channel_id)
            C.ok("voice", f"Joining voice channel #{self.channel_name} ({self.channel_id}) [op 4 flags: 2]")
            threading.Thread(target=self.request_vc_sync, args=(self.guild_id, self.channel_id), daemon=True).start()
        except Exception as exc:
            C.err("voice", f"Failed to join voice channel: {exc}")
            self._cleanup_gui(self.guild_id)
            return

        self._ticker_thread = threading.Thread(target=self._stream_ticker, daemon=True)
        self._ticker_thread.start()
        self._status_thread = threading.Thread(target=self._status_display, daemon=True)
        self._status_thread.start()

        while self.running and not self._stop_event.is_set():
            self._emit_ui()
            self._stop_event.wait(1.0)

        self._cleanup_gui(self.guild_id)

    def _cleanup_gui(self, guild_id: str = "") -> None:
        C = self.console
        self.running = False
        self.voice_connected = False
        self.stream_connected = False
        self.voice_joined_at = 0.0
        target_guild = guild_id or self.guild_id

        self._end_science_cycle()

        if self.ws and not self.ws.closed and self.stream_key:
            try:
                self.ws.send(json.dumps({"op": 19, "d": {"stream_key": self.stream_key}}))
            except Exception:
                pass

        if self.ws and not self.ws.closed and not self._user_left_vc and not self._was_already_in_vc and target_guild:
            try:
                self._send_voice_state(None, target_guild)
            except Exception:
                pass

        if self.viewer_engine:
            self.viewer_engine.stop()
            self.viewer_engine = None
        if self.stream_conn:
            self.stream_conn.close()
        if self.voice_conn:
            self.voice_conn.close()
        if self.ws:
            time.sleep(0.3)
            self.ws.close()

        if self.stream_connected or self.stream_ever_active:
            counted_hours = self.counted_stream_seconds / 3600.0
            if self.counted_stream_seconds >= 10:
                self.state.total_stream_hours_claimed += counted_hours
                self.state.total_stream_sessions += 1
                self.state.save()
                C.ok("stream", f"Ended · {stream.format_timer(self.counted_stream_seconds)} ({counted_hours:.2f}h) counted streaming hours")
                end_hours = stream._read_streaming_badge_progress(self.state.token, self.session.super_props)
                if end_hours is not None:
                    delta = f" (+{end_hours - self._badge_start_hours:.2f}h)" if self._badge_start_hours is not None else ""
                    C.ok("badge", f"Discord Streaming badge now at {end_hours:.2f}h{delta}")
            else:
                C.info("stream", "Stream session ended (<10s counted).")
        else:
            C.info("stream", "Stream session stopped.")
        self._emit_ui()


class StreamController:
    """Manages Go Live streaming engine, Server/Channel explorer, Consent, and Alt Watcher."""

    def __init__(self, bus: EventBus, creds: CredentialsStore) -> None:
        self.bus = bus
        self.creds = creds
        self.console = ConsoleAdapter(bus, category="stream")
        self._lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self.engine: GuiGatewayStreamEngine | None = None
        self._last_consent: dict[str, Any] = {"checked": False, "personalization": None, "usage_statistics": None}
        self._last_live_badge: dict[str, Any] = {"hours": None, "checked_at": 0}
        self._guilds_cache: tuple[float, dict[str, Any]] = (0.0, {})
        self._channels_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._member_profile_cache: dict[tuple[str, str], tuple[float, dict[str, Any]]] = {}

    def invalidate_caches(self, clear_guilds: bool = True) -> None:
        with self._cache_lock:
            if clear_guilds:
                self._guilds_cache = (0.0, {})
            self._channels_cache.clear()
            self._member_profile_cache.clear()
        if clear_guilds:
            self._last_consent = {"checked": False, "personalization": None, "usage_statistics": None}
            self._last_live_badge = {"hours": None, "checked_at": 0}

    def _emit_status(self) -> None:
        self.bus.publish("stream_status", self.status_snapshot())

    def fetch_guilds(self, force: bool = False) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "No Main Discord token configured. Add one in Configuration."}
        now = time.time()
        if not force:
            with self._cache_lock:
                ts, cached = self._guilds_cache
                if cached and (now - ts) < 12.0:
                    return dict(cached)
        status, data = stream._discord_api_get("https://discord.com/api/v9/users/@me/guilds", tok, _shared_super_props())
        if status != 200 or not isinstance(data, list):
            return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": _friendly_discord_error(status, "Fetch servers")}
        guilds = []
        for g in data:
            gid = str(g.get("id", ""))
            icon = g.get("icon")
            icon_url = f"https://cdn.discordapp.com/icons/{gid}/{icon}.png?size=128" if icon else ""
            guilds.append({
                "id": gid,
                "name": g.get("name", "Server"),
                "icon_url": icon_url,
                "owner": bool(g.get("owner")),
                "features": g.get("features") or [],
            })
        guilds.sort(key=lambda x: x["name"].lower())
        res = {"ok": True, "guilds": guilds}
        with self._cache_lock:
            self._guilds_cache = (now, res)
        return res

    def fetch_voice_channels(self, guild_id: str, force: bool = False) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "No Main Discord token configured. Add one in Configuration."}
        now = time.time()
        if not force:
            with self._cache_lock:
                ts, cached = self._channels_cache.get(guild_id, (0.0, {}))
                if cached and (now - ts) < 12.0:
                    return dict(cached)
        status, data = stream._discord_api_get(f"https://discord.com/api/v9/guilds/{guild_id}/channels", tok, _shared_super_props())
        if status != 200 or not isinstance(data, list):
            return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": _friendly_discord_error(status, "Fetch channels")}
        categories = {str(c["id"]): c.get("name", "") for c in data if c.get("type") == 4}
        vcs = []
        for c in data:
            if c.get("type") in (2, 13):
                vcs.append({
                    "id": str(c.get("id", "")),
                    "name": c.get("name", "voice"),
                    "type": "stage" if c.get("type") == 13 else "voice",
                    "category": categories.get(str(c.get("parent_id") or ""), ""),
                    "bitrate": c.get("bitrate", 64000),
                    "user_limit": c.get("user_limit", 0),
                    "position": c.get("position", 0),
                })
        vcs.sort(key=lambda x: x["position"])
        res = {"ok": True, "channels": vcs}
        with self._cache_lock:
            self._channels_cache[guild_id] = (now, res)
        return res

    def _enrich_explorer_from_cache(self, explorer: dict[str, Any]) -> dict[str, Any]:
        gid = str(explorer.get("guild_id") or "")
        users = explorer.get("channel_users") or []
        now = time.time()
        with self._cache_lock:
            for u in users:
                uid = str(u.get("id") or "")
                ts, cached = self._member_profile_cache.get((gid, uid), (0.0, {}))
                if cached and (now - ts) < 300.0:
                    if str(u.get("display_name") or "").startswith("User "):
                        u["display_name"] = cached.get("display_name") or u["display_name"]
                        u["username"] = cached.get("username") or u["username"]
                    if cached.get("avatar_url") and "/embed/avatars/" in str(u.get("avatar_url") or ""):
                        u["avatar_url"] = cached["avatar_url"]
                    if not u.get("clan_tag") and cached.get("clan_tag"):
                        u["clan_tag"] = cached["clan_tag"]
                        u["clan_badge_url"] = cached.get("clan_badge_url") or ""
        return explorer

    def _resolve_missing_vc_profiles(self, guild_id: str, users: list[dict[str, Any]]) -> None:
        if not guild_id or not users:
            return
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return
        now = time.time()
        to_fetch: list[str] = []
        with self._cache_lock:
            for u in users:
                uid = str(u.get("id") or "")
                if not uid or not uid.isdigit():
                    continue
                needs_name = str(u.get("display_name") or "").startswith("User ")
                needs_av = "/embed/avatars/" in str(u.get("avatar_url") or "")
                ts, cached = self._member_profile_cache.get((guild_id, uid), (0.0, {}))
                if (needs_name or needs_av) and (not cached or (now - ts) >= 300.0):
                    to_fetch.append(uid)
        if not to_fetch:
            return
        sp = _shared_super_props()
        for uid in to_fetch[:6]:
            st, mdata = stream._discord_api_get(f"https://discord.com/api/v9/guilds/{guild_id}/members/{uid}", tok, sp)
            uobj = None
            mobj = None
            if st == 200 and isinstance(mdata, dict):
                mobj = mdata
                uobj = mdata.get("user") if isinstance(mdata.get("user"), dict) else {}
            else:
                st2, udata = stream._discord_api_get(f"https://discord.com/api/v9/users/{uid}", tok, sp)
                if st2 == 200 and isinstance(udata, dict):
                    uobj = udata
            if not uobj:
                continue
            if self.engine:
                self.engine._ingest_user_obj(uobj, mobj, guild_id=guild_id)
            disp = (mobj or {}).get("nick") or uobj.get("global_name") or uobj.get("username") or f"User {uid[-4:]}"
            av_url = stream.GatewayStreamEngine._build_avatar_url(
                uid,
                uobj.get("avatar"),
                guild_id,
                (mobj or {}).get("avatar"),
            )
            pg = uobj.get("primary_guild") or uobj.get("clan") or {}
            clan_tag = str(pg.get("tag") or "") if isinstance(pg, dict) else ""
            clan_badge = (
                f"https://cdn.discordapp.com/clan-badges/{pg.get('identity_guild_id')}/{pg.get('badge')}.png?size=32"
                if (isinstance(pg, dict) and pg.get("identity_guild_id") and pg.get("badge"))
                else ""
            )
            with self._cache_lock:
                self._member_profile_cache[(guild_id, uid)] = (
                    time.time(),
                    {
                        "display_name": disp,
                        "username": str(uobj.get("username") or disp),
                        "avatar_url": av_url,
                        "clan_tag": clan_tag,
                        "clan_badge_url": clan_badge,
                    },
                )

    def refresh_explorer(self, guild_id: str = "", channel_id: str = "", force: bool = False) -> dict[str, Any]:
        eng = self.engine
        eff_gid = str(guild_id or (eng.guild_id if eng else "") or "").strip()
        eff_cid = str(channel_id or (eng.channel_id if eng else "") or "").strip()
        if eng and eng.running and eff_gid:
            eng.request_vc_sync(eff_gid, eff_cid)
        guilds_res = self.fetch_guilds(force=force)
        channels_res = self.fetch_voice_channels(eff_gid, force=force) if eff_gid else {"ok": True, "channels": []}
        if eng:
            explorer = eng.get_channel_explorer_state(eff_gid, eff_cid)
            if not eng.guild_name and eff_gid and guilds_res.get("ok"):
                match_g = next((g for g in guilds_res.get("guilds") or [] if g["id"] == eff_gid), None)
                if match_g:
                    eng.guild_name = match_g["name"]
            self._resolve_missing_vc_profiles(eff_gid, explorer.get("channel_users") or [])
            explorer = self._enrich_explorer_from_cache(eng.get_channel_explorer_state(eff_gid, eff_cid))
        else:
            explorer = {
                "guild_id": eff_gid,
                "channel_id": eff_cid,
                "channel_counts": {},
                "channel_users": [],
                "voice_joined_at": 0.0,
                "voice_elapsed_seconds": 0.0,
            }
        return {
            "ok": bool(guilds_res.get("ok")),
            "error": guilds_res.get("error") or channels_res.get("error") or "",
            "guilds": guilds_res.get("guilds") or [],
            "channels": channels_res.get("channels") or [],
            "guild_id": eff_gid,
            "channel_id": eff_cid,
            "explorer": explorer,
            "rate_limiter": RATE_LIMITER.stats_snapshot(),
            "safe_refresh_seconds": 15,
        }

    def check_consent_and_badge(self) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "error": "Main token missing"}
        sp = _shared_super_props()
        headers = {
            "authorization": tok,
            "user-agent": stream.USER_AGENT,
            "x-super-properties": sp,
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        c_status, c_data, _ = RATE_LIMITER.request_json(stream.CONSENT_URL, method="GET", headers=headers, token=tok, timeout=10)
        if c_status == 200 and isinstance(c_data, dict):
            self._last_consent = {
                "checked": True,
                "personalization": bool((c_data.get("personalization") or {}).get("consented")),
                "usage_statistics": bool((c_data.get("usage_statistics") or {}).get("consented")),
            }
        else:
            self._last_consent = {"checked": True, "error": f"HTTP {c_status}"}

        live = self.creds.get_live_badges(force=True)
        live_hours = live.get("streaming")
        if live_hours is None:
            live_hours = stream._read_streaming_badge_progress(tok, sp)
        if live_hours is not None:
            self._last_live_badge = {"hours": live_hours, "checked_at": int(time.time())}
        return {"ok": True, "consent": self._last_consent, "live_badge": self._last_live_badge}

    def grant_consent(self) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "error": "Main token missing"}
        headers = {
            "authorization": tok,
            "content-type": "application/json",
            "user-agent": _shared_user_agent(),
            "x-super-properties": _shared_super_props(),
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        status, _, _ = RATE_LIMITER.request_bytes(
            stream.CONSENT_URL,
            method="POST",
            headers=headers,
            data=json.dumps({"grant": ["personalization", "usage_statistics"], "revoke": []}).encode("utf-8"),
            token=tok,
            timeout=10,
        )
        if 200 <= status < 300:
            self.console.ok("consent", "Enabled Personalization & Usage Statistics via /users/@me/consent")
            return self.check_consent_and_badge()
        return {"ok": False, "error": f"HTTP {status}"}

    def start(self, guild_id: str = "", channel_id: str = "", guild_name: str = "") -> dict[str, Any]:
        with self._lock:
            if self.engine and self.engine.running:
                return {"ok": False, "error": "Stream is already active"}
            state = stream.State.load()
            if not state.has_token:
                return {"ok": False, "error": "Main Discord token is required (configure in Settings)."}
            if not state.has_cookie:
                if not stream._refresh_cookie_preserving_clearance(state) or not state.has_cookie:
                    return {"ok": False, "error": "Cloudflare cookie / base cookies required (configure in Settings)."}
            sess = stream.Session.new()
            try:
                stream.ensure_token(state, sess.super_props)
            except Exception as exc:
                return {"ok": False, "error": f"Token/analytics validation failed: {exc}"}
            consent_res = self.creds.ensure_discord_privacy_consent()
            if not consent_res.get("ok") and consent_res.get("token_invalid"):
                return {"ok": False, "error": str(consent_res.get("error") or "Invalid Discord token (HTTP 401).")}
            if consent_res.get("enabled_now"):
                self.console.ok("consent", "Auto-enabled Discord Data & Privacy toggles (Improve Discord & Personalize).")
            self.engine = GuiGatewayStreamEngine(state, sess, self.console, self.bus, on_emit=self._emit_status)
            self._emit_status()

        def _runner() -> None:
            try:
                self.engine.start_stream(guild_id=guild_id, channel_id=channel_id, guild_name=guild_name)
            except Exception as exc:
                ERROR_HANDLER.capture("stream", "Stream runtime error", exc)
            finally:
                if self.engine and self.engine.running:
                    self.engine.running = False
                self._emit_status()

        threading.Thread(target=_runner, daemon=True).start()
        return {"ok": True}

    def stop(self) -> dict[str, Any]:
        if self.engine and self.engine.running:
            self.engine.stop_nonblocking()
            self.console.warn("stream", "Gracefully stopping Go Live stream & flushing video_stream_ended...")
            return {"ok": True}
        return {"ok": True, "note": "Not running"}

    def force_rejoin(self) -> dict[str, Any]:
        if self.engine and self.engine.running:
            threading.Thread(target=self.engine._force_rejoin_voice, daemon=True).start()
            return {"ok": True}
        return {"ok": False, "error": "Stream not running"}

    def status_snapshot(self) -> dict[str, Any]:
        sess = self.creds.read_session()
        claimed = float(sess.get("total_stream_hours_claimed") or 0.0)
        sessions_count = int(sess.get("total_stream_sessions") or 0)
        base_snap = self.engine.snapshot() if self.engine else {
            "running": False,
            "gateway_ready": False,
            "voice_connected": False,
            "stream_connected": False,
            "stream_ever_active": False,
            "stream_key": "",
            "voice_endpoint": "",
            "stream_endpoint": "",
            "voice_msid": "",
            "stream_msid": "",
            "dave_protocol_version": 0,
            "dave_ready": False,
            "sfu_pixel_demand": 0,
            "sfu_pixel_any": False,
            "guild_id": sess.get("last_guild_id") or "",
            "guild_name": "",
            "channel_id": sess.get("last_channel_id") or "",
            "channel_name": "",
            "voice_joined_at": 0.0,
            "voice_elapsed_seconds": 0.0,
            "viewers": 0,
            "channel_members": [],
            "stream_viewer_ids": [],
            "explorer": {
                "guild_id": sess.get("last_guild_id") or "",
                "channel_id": sess.get("last_channel_id") or "",
                "channel_counts": {},
                "channel_users": [],
                "voice_joined_at": 0.0,
                "voice_elapsed_seconds": 0.0,
            },
            "science_ok": False,
            "science_status": 0,
            "dave_telemetry_sent": False,
            "consent": self._last_consent,
            "counted_stream_seconds": 0.0,
            "wall_elapsed_seconds": 0.0,
            "cycle_elapsed_seconds": 0.0,
            "cycle_remaining_seconds": float(stream.MAX_CYCLE_SECONDS),
            "badge_baseline_hours": self._last_live_badge.get("hours"),
            "video_file": "assets/video.mp4" if (ROOT_DIR / "assets" / "video.mp4").exists() else "Opus Silence Fallback",
            "preview_thumb": "",
            "watcher": {
                "enabled": bool((sess.get("viewer_token") or "").strip()),
                "running": False,
                "username": "",
                "user_id": "",
                "voice_ready": False,
                "stream_watching_media": False,
                "strategy_idx": 0,
                "voice_dave_ready": False,
                "stream_dave_ready": False,
                "voice_endpoint": "",
                "stream_endpoint": "",
            },
        }
        live = self.creds.get_live_badges()
        app_st_tier = compute_tier_summary(claimed, STREAMING_TIERS)
        live_st_val = live.get("streaming") if live.get("ok") else None
        if live_st_val is not None:
            self._last_live_badge = {"hours": live_st_val, "checked_at": int(live.get("fetched_at") or time.time())}
            if base_snap.get("badge_baseline_hours") is None:
                base_snap["badge_baseline_hours"] = live_st_val
        if isinstance(base_snap.get("explorer"), dict):
            base_snap["explorer"] = self._enrich_explorer_from_cache(base_snap["explorer"])
        base_snap.update({
            "total_stream_hours_claimed": round(claimed, 2),
            "total_stream_sessions": sessions_count,
            "streaming_tier": app_st_tier,
            "live_api_ok": bool(live.get("ok") and live_st_val is not None),
            "live_streaming_hours": float(live_st_val) if live_st_val is not None else round(claimed, 2),
            "live_streaming_tier": compute_tier_summary(float(live_st_val), STREAMING_TIERS) if live_st_val is not None else app_st_tier,
            "has_ffmpeg": bool(shutil.which("ffmpeg")),
            "has_crypto": stream.HAS_CRYPTO,
            "has_dave": stream.HAS_DAVE,
            "has_viewer_token": bool((sess.get("viewer_token") or "").strip()),
            "rate_limiter": RATE_LIMITER.stats_snapshot(),
        })
        return base_snap


class ProfileController:
    """Wraps refactored profile.py logic for the Profile & Badges view."""

    def __init__(self, bus: EventBus, creds: CredentialsStore) -> None:
        self.bus = bus
        self.creds = creds

    def inspect(self, target_id: str = "") -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        uid = (target_id or "").strip()
        report = profile.fetch_profile_report(tok, uid, super_props=_shared_super_props(), user_agent=_shared_user_agent())
        if report.get("ok"):
            u = report["user"]
            self.bus.emit_log("profile", "ok", "profile", f"Loaded profile for {u['global_name']} (@{u['username']}, {len(report['equipped_badges'])} badges)")
        else:
            self.bus.emit_log("profile", "err", "profile", report.get("error", "Profile inspect failed"))
        return report


class BadgeStudioController:
    """Provides complete Discord badge catalog + synced live account unlock status."""

    def __init__(self, bus: EventBus, creds: CredentialsStore) -> None:
        self.bus = bus
        self.creds = creds
        self._lock = threading.Lock()
        self._sync_cache: dict[str, Any] = {"token": "", "fetched_at": 0.0, "sync": None}

    def invalidate_cache(self) -> None:
        with self._lock:
            self._sync_cache = {"token": "", "fetched_at": 0.0, "sync": None}

    @staticmethod
    def _normalize_badge_id(raw_id: str) -> str:
        bid = str(raw_id or "").lower().strip()
        if bid.startswith("premium"):
            return "premium"
        if bid.startswith("guild_booster"):
            return "guild_booster"
        if bid.startswith("gifting"):
            return "gifting"
        aliases = {
            "discord_employee": "staff",
            "partnered_server_owner": "partner",
            "verified_bot_developer": "verified_developer",
            "early_verified_bot_developer": "verified_developer",
            "hypesquad_events": "hypesquad",
            "last_meadow": "april_fools_2026",
            "lootbox": "april_fools_2024",
        }
        return aliases.get(bid, bid)

    def _compute_sync(self, tok: str, force: bool = False) -> dict[str, Any]:
        clean = (tok or "").strip()
        if not clean:
            self.invalidate_cache()
            return {"synced": False, "has_token": False, "error": ""}

        now = time.time()
        rl_snap = RATE_LIMITER.stats_snapshot()
        with self._lock:
            same = self._sync_cache.get("token") == clean
            cached = self._sync_cache.get("sync")
            if same and cached and (not force) and (now - float(self._sync_cache.get("fetched_at") or 0.0)) < 60.0:
                return dict(cached)
            if same and cached and rl_snap.get("global_paused"):
                res = dict(cached)
                res["rate_limited"] = True
                return res

        if rl_snap.get("global_paused") and not force:
            return {"synced": False, "has_token": True, "rate_limited": True, "error": "Paused by rate guard"}

        report = profile.fetch_profile_report(clean, "", super_props=_shared_super_props(), user_agent=_shared_user_agent())
        if not report.get("ok"):
            return {
                "synced": False,
                "has_token": True,
                "token_invalid": bool(report.get("token_invalid") or report.get("status") == 401),
                "rate_limited": bool(report.get("rate_limited") or report.get("status") == 429),
                "error": report.get("error") or "Failed to sync profile with token",
            }

        equipped_map: dict[str, dict[str, Any]] = {}
        for b in report.get("equipped_badges") or []:
            norm = self._normalize_badge_id(b.get("id", ""))
            if norm:
                equipped_map[norm] = b

        gt = report.get("game_time") or {}
        gv = report.get("game_variety") or {}
        st = report.get("streaming") or {}
        lon = report.get("longevity") or {}
        nit = report.get("nitro") or {}
        bst = report.get("boost") or {}

        gifting_tier = 0
        gifting_asset = ""
        if "gifting" in equipped_map:
            g_entry = equipped_map["gifting"]
            g_hay = f"{g_entry.get('asset', '')} {g_entry.get('description', '')}".lower()
            for row in GIFTING_TIERS:
                if row["name"].lower() in g_hay:
                    gifting_tier = row["tier"]
                    gifting_asset = row["asset"]
            if gifting_tier == 0:
                gifting_tier = 1
                gifting_asset = g_entry.get("asset") or GIFTING_TIERS[0]["asset"]

        unlocked_map: dict[str, dict[str, Any]] = {}
        user_badges = [b for b in BADGE_CATALOG if b.get("category") != "bot_app"]
        hypesquad_ids = {"hypesquad_house_1", "hypesquad_house_2", "hypesquad_house_3"}
        any_hypesquad_unlocked = any(hid in equipped_map for hid in hypesquad_ids)
        badges_availed = 0
        claimable_availed = 0
        claimable_total = 0
        tiers_unlocked = 0
        total_tiers = 0

        for entry in BADGE_CATALOG:
            bid = entry["id"]
            is_user_badge = entry.get("category") != "bot_app"
            tiers = entry.get("tiers") or []
            max_t = len(tiers)
            eq_obj = equipped_map.get(bid)
            is_equipped = eq_obj is not None
            cur_t = 0
            cur_name = ""
            pct = 0.0
            val_disp = ""
            next_disp = ""
            cur_asset = entry["asset"]

            if bid == "game_time":
                cur_t = int(gt.get("tier") or 0)
                cur_name = str(gt.get("tier_name") or "")
                pct = float(gt.get("percent") or 0.0)
                val_disp = str(gt.get("display_value") or "0h")
                next_disp = "MAX Tier Reached" if gt.get("next_name") == "MAX" else f"Next: {gt.get('next_name')} ({gt.get('next_req')}h)"
                if gt.get("asset"):
                    cur_asset = str(gt["asset"])
                unlocked = cur_t > 0 or is_equipped
            elif bid == "game_variety":
                cur_t = int(gv.get("tier") or 0)
                cur_name = str(gv.get("tier_name") or "")
                pct = float(gv.get("percent") or 0.0)
                val_disp = str(gv.get("display_value") or "0 games")
                next_disp = "MAX Tier Reached" if gv.get("next_name") == "MAX" else f"Next: {gv.get('next_name')} ({gv.get('next_req')} games)"
                if gv.get("asset"):
                    cur_asset = str(gv["asset"])
                unlocked = cur_t > 0 or is_equipped
            elif bid == "streaming":
                cur_t = int(st.get("tier") or 0)
                cur_name = str(st.get("tier_name") or "")
                pct = float(st.get("percent") or 0.0)
                val_disp = str(st.get("display_value") or "0h")
                next_disp = "MAX Tier Reached" if st.get("next_name") == "MAX" else f"Next: {st.get('next_name')} ({st.get('next_req')}h)"
                if st.get("asset"):
                    cur_asset = str(st["asset"])
                unlocked = cur_t > 0 or is_equipped
            elif bid == "orb_void":
                ov_thrown = 0
                try:
                    st_b, raw_b, _ = RATE_LIMITER.request_bytes(
                        "https://discord.com/api/v9/users/@me/badges",
                        method="GET",
                        headers={
                            "authorization": clean,
                            "user-agent": _shared_user_agent(),
                            "x-super-properties": _shared_super_props(),
                        },
                        token=clean,
                        timeout=10,
                    )
                    if 200 <= st_b < 300 and raw_b:
                        bdata = json.loads(raw_b.decode("utf-8", errors="replace"))
                        brows = bdata if isinstance(bdata, list) else (bdata.get("badges", []) if isinstance(bdata, dict) else [])
                        brow = next((r for r in brows if isinstance(r, dict) and r.get("badge_id") == 23), None)
                        if brow and isinstance(brow.get("progress"), list) and brow["progress"]:
                            ov_thrown = max(0, int(float((brow["progress"][0] or {}).get("current") or 0)))
                except Exception:
                    ov_thrown = 0
                ov_cur = next((t for t in reversed(OrbVoidController.TIERS) if ov_thrown >= t["threshold"]), None)
                ov_next = next((t for t in OrbVoidController.TIERS if ov_thrown < t["threshold"]), None)
                ov_idx = (OrbVoidController.TIERS.index(ov_cur) + 1) if ov_cur else 0
                cur_t = ov_idx
                cur_name = ov_cur["name"] if ov_cur else ""
                pct = round((ov_idx / len(OrbVoidController.TIERS)) * 100.0, 1)
                val_disp = f"{ov_thrown:,} Orbs"
                next_disp = "MAX Tier Reached" if not ov_next else f"Next: {ov_next['name']} ({ov_next['threshold']:,} Orbs)"
                if ov_cur:
                    cur_asset = f"assets/orb-void/{ov_cur['slug']}.svg"
                unlocked = cur_t > 0 or is_equipped
            elif bid == "account_age":
                cur_t = int(lon.get("tier") or 0)
                cur_name = str(lon.get("tier_name") or "")
                pct = float(lon.get("percent") or 0.0)
                val_disp = f"{lon.get('age_str', '')}"
                next_disp = "MAX 10+ Yrs Reached" if lon.get("next_name") == "MAX" else f"{lon.get('days_remaining', 0)}d to {lon.get('next_name')}"
                if lon.get("asset"):
                    cur_asset = str(lon["asset"])
                unlocked = is_equipped or cur_t > 0
            elif bid == "premium":
                unlocked = bool(nit.get("active") or is_equipped)
                cur_t = int(nit.get("tier") or (1 if unlocked else 0)) if unlocked else 0
                cur_name = str(nit.get("tier_name") or nit.get("label") or ("Active Nitro" if unlocked else ""))
                pct = float(nit.get("percent") or 0.0)
                val_disp = f"{nit.get('days', 0)}d streak" if nit.get("active") else ("Equipped" if unlocked else "Not subscribed")
                next_disp = str(nit.get("next_unlock") or ("—" if not unlocked else "Active"))
                if nit.get("asset") and unlocked:
                    cur_asset = str(nit["asset"])
            elif bid == "guild_booster":
                unlocked = bool(bst.get("active") or is_equipped)
                cur_t = int(bst.get("tier") or (1 if unlocked else 0)) if unlocked else 0
                cur_name = str(bst.get("tier_name") or "")
                pct = float(bst.get("percent") or 0.0)
                val_disp = f"{bst.get('days', 0)}d streak" if bst.get("active") else ("Equipped" if unlocked else "No active boost")
                next_disp = str(bst.get("next_unlock") or ("—" if not unlocked else "Active"))
                if bst.get("asset") and unlocked:
                    cur_asset = str(bst["asset"])
            elif bid == "gifting":
                unlocked = is_equipped
                cur_t = gifting_tier
                cur_name = GIFTING_TIERS[gifting_tier - 1]["name"] if gifting_tier > 0 else ""
                pct = round((gifting_tier / len(GIFTING_TIERS)) * 100.0, 1) if gifting_tier > 0 else 0.0
                val_disp = f"Tier {gifting_tier} ({cur_name})" if unlocked else "Not unlocked"
                if gifting_asset:
                    cur_asset = gifting_asset
            else:
                unlocked = is_equipped
                if bid in hypesquad_ids and any_hypesquad_unlocked and not unlocked:
                    val_disp = "Switchable (another House active)"
                else:
                    val_disp = str(eq_obj.get("description") or "Unlocked on profile") if is_equipped else "Not on profile"

            if is_user_badge:
                if entry.get("claimable") and bid not in hypesquad_ids:
                    claimable_total += 1
                    if unlocked:
                        claimable_availed += 1
                if unlocked:
                    badges_availed += 1
                if max_t > 0:
                    total_tiers += max_t
                    tiers_unlocked += max(0, min(max_t, cur_t))

            unlocked_map[bid] = {
                "unlocked": bool(unlocked),
                "equipped": bool(is_equipped),
                "group_claimed": bool(bid in hypesquad_ids and any_hypesquad_unlocked and not unlocked),
                "current_tier": cur_t,
                "max_tier": max_t,
                "current_tier_name": cur_name,
                "progress_pct": round(pct, 1),
                "value_display": val_disp,
                "next_display": next_disp,
                "current_asset": cur_asset,
            }

        # The 3 HypeSquad Houses are mutually exclusive (max 1 active badge)
        claimable_total += 1
        if any_hypesquad_unlocked:
            claimable_availed += 1

        sync_payload = {
            "synced": True,
            "has_token": True,
            "rate_limited": False,
            "user": report.get("user") or {},
            "badges_availed": badges_availed,
            "total_user_badges": len(user_badges),
            "tiers_unlocked": tiers_unlocked,
            "total_tiers": total_tiers,
            "claimable_availed": claimable_availed,
            "claimable_total": claimable_total,
            "unlocked_map": unlocked_map,
            "fetched_at": int(now),
        }
        with self._lock:
            self._sync_cache = {"token": clean, "fetched_at": now, "sync": sync_payload}
        return dict(sync_payload)

    def get_studio_payload(self, force: bool = False) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        profile_sync = self._compute_sync(tok, force=force)
        return {
            "ok": True,
            "catalog": BADGE_CATALOG,
            "server_badges": SERVER_BADGES,
            "special_flairs": SPECIAL_FLAIRS,
            "hall_of_fame": HALL_OF_FAME_ITEMS,
            "guild_tags": GUILD_TAG_ICONS,
            "profile_sync": profile_sync,
            "sources": [
                {"label": "mezotv/discord-badges", "url": "https://github.com/mezotv/discord-badges"},
                {"label": "Discord Support Badge Guide", "url": "https://support.discord.com/hc/en-us/articles/44369363856663-Discord-Profile-Badges-What-Each-Badge-Means"},
            ],
        }


class HypeSquadController:
    """Direct Discord HypeSquad Online House selector (/api/v9/hypesquad/online)."""

    HYPESQUAD_URL = "https://discord.com/api/v9/hypesquad/online"

    HOUSES: list[dict[str, Any]] = [
        {
            "house_id": 1,
            "badge_id": "hypesquad_house_1",
            "name": "House of Bravery",
            "short_name": "Bravery",
            "asset": "/assets/hype-squad-bravery.svg",
            "accent": "#9b84ec",
            "tagline": "Courage, Boldness & Action",
            "traits": ["Bold", "Fearless", "Action-First"],
            "description": (
                "The universe needs people to lead the charge when it gets dark. Bravery is home to bold, "
                "high-energy personalities who step up first, champion their communities, and never back down."
            ),
        },
        {
            "house_id": 2,
            "badge_id": "hypesquad_house_2",
            "name": "House of Brilliance",
            "short_name": "Brilliance",
            "asset": "/assets/hype-squad-brilliance.svg",
            "accent": "#f47b67",
            "tagline": "Wit, Discipline & Strategy",
            "traits": ["Strategic", "Sharp", "Driven"],
            "description": (
                "Success takes patience, precision, and a sharp mind. Brilliance attracts natural problem-solvers "
                "and quick-witted strategists who inspire others through creativity and focus."
            ),
        },
        {
            "house_id": 3,
            "badge_id": "hypesquad_house_3",
            "name": "House of Balance",
            "short_name": "Balance",
            "asset": "/assets/hype-squad-balance.svg",
            "accent": "#45ddc0",
            "tagline": "Harmony, Empathy & Poise",
            "traits": ["Calm", "Empathetic", "Steady"],
            "description": (
                "Even the loudest rooms need a steady anchor. Balance is made up of approachable, level-headed "
                "voices who bring people together, keep harmony intact, and adapt to any moment."
            ),
        },
    ]

    def __init__(self, bus: EventBus, creds: CredentialsStore, badge_studio: BadgeStudioController) -> None:
        self.bus = bus
        self.creds = creds
        self.badge_studio = badge_studio

    def _build_headers(self, tok: str, with_json: bool = False) -> dict[str, str]:
        headers = {
            "authorization": tok,
            "user-agent": _shared_user_agent(),
            "x-super-properties": _shared_super_props(),
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
        }
        if with_json:
            headers["content-type"] = "application/json"
        return headers

    def get_status(self, force: bool = False) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {
                "ok": True,
                "has_token": False,
                "synced": False,
                "rate_limited": False,
                "error": "",
                "active_house_id": None,
                "user": None,
                "houses": self.HOUSES,
            }

        sync = self.badge_studio._compute_sync(tok, force=force)
        unlocked_map = sync.get("unlocked_map") or {}
        active_house_id: int | None = None
        for h in self.HOUSES:
            if (unlocked_map.get(h["badge_id"]) or {}).get("unlocked"):
                active_house_id = h["house_id"]
                break

        return {
            "ok": True,
            "has_token": True,
            "synced": bool(sync.get("synced")),
            "token_invalid": bool(sync.get("token_invalid")),
            "rate_limited": bool(sync.get("rate_limited")),
            "error": str(sync.get("error") or ""),
            "active_house_id": active_house_id,
            "user": sync.get("user") or None,
            "houses": self.HOUSES,
        }

    def join_house(self, house_id: int) -> dict[str, Any]:
        target = next((h for h in self.HOUSES if h["house_id"] == house_id), None)
        if not target:
            return {"ok": False, "error": "Invalid HypeSquad house_id (expected 1, 2, or 3)."}

        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "error": "Main Discord token is required (configure in Configuration)."}

        rl_snap = RATE_LIMITER.stats_snapshot()
        if rl_snap.get("global_paused"):
            return {"ok": False, "error": "Paused by Rate Guard. Please wait for cooldown."}

        headers = self._build_headers(tok, with_json=True)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.HYPESQUAD_URL,
            method="POST",
            headers=headers,
            data=json.dumps({"house_id": house_id}).encode("utf-8"),
            token=tok,
            timeout=12,
        )
        if 200 <= status < 300:
            self.bus.emit_log("profile", "ok", "hypesquad", f"Joined {target['name']} (house_id={house_id})")
            self.badge_studio.invalidate_cache()
            res = self.get_status(force=True)
            if not res.get("active_house_id"):
                res["active_house_id"] = house_id
            res["message"] = f"Successfully joined {target['name']}!"
            return res

        detail = ""
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(parsed, dict) and parsed.get("message"):
                detail = str(parsed["message"])
        except Exception:
            pass
        if status == 405:
            err_msg = (
                "Discord has disabled joining or switching HypeSquad Houses "
                "(POST /api/v9/hypesquad/online returns HTTP 405 Method Not Allowed). "
                "You can still remove an existing house using Leave House."
            )
        else:
            err_msg = _friendly_discord_error(status, f"Join {target['name']}", detail)
        self.bus.emit_log("profile", "error", "hypesquad", f"Failed to join {target['name']}: {err_msg}")
        return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": err_msg}

    def leave_house(self) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        if not tok:
            return {"ok": False, "error": "Main Discord token is required (configure in Configuration)."}

        rl_snap = RATE_LIMITER.stats_snapshot()
        if rl_snap.get("global_paused"):
            return {"ok": False, "error": "Paused by Rate Guard. Please wait for cooldown."}

        headers = self._build_headers(tok, with_json=False)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.HYPESQUAD_URL,
            method="DELETE",
            headers=headers,
            token=tok,
            timeout=12,
        )
        if 200 <= status < 300:
            self.bus.emit_log("profile", "ok", "hypesquad", "Left current HypeSquad House")
            self.badge_studio.invalidate_cache()
            res = self.get_status(force=True)
            res["active_house_id"] = None
            res["message"] = "Left HypeSquad House and removed badge from profile."
            return res

        detail = ""
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(parsed, dict) and parsed.get("message"):
                detail = str(parsed["message"])
        except Exception:
            pass
        err_msg = _friendly_discord_error(status, "Leave HypeSquad", detail)
        self.bus.emit_log("profile", "error", "hypesquad", f"Failed to leave HypeSquad: {err_msg}")
        return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": err_msg}


class OrbVoidController:
    """Discord Virtual Currency Orb Void controller with live balance & badge tracking."""

    ORB_VOID_URL = "https://discord.com/api/v9/users/@me/virtual-currency/orb-void"
    ORB_BALANCE_URL = "https://discord.com/api/v9/users/@me/virtual-currency/balance"
    BADGES_URL = "https://discord.com/api/v9/users/@me/badges"
    ORB_VOID_SINK_ID = "1586948886608478208"
    ORB_VOID_BADGE_ID = 23
    ROLLOUT_NOTE = (
        "The Void badge is currently being tested on select accounts by Discord "
        "and will roll out more broadly soon."
    )

    TIERS: tuple[dict[str, Any], ...] = (
        {"name": "Eclipse", "slug": "eclipse", "threshold": 1, "colors": ["#809aa8"]},
        {"name": "Meteorite", "slug": "meteorite", "threshold": 500, "colors": ["#5e93ac"]},
        {"name": "Comet", "slug": "comet", "threshold": 1_000, "colors": ["#2e82a8"]},
        {"name": "Aurora", "slug": "aurora", "threshold": 5_000, "colors": ["#0886dc"]},
        {"name": "Protostar", "slug": "protostar", "threshold": 10_000, "colors": ["#10c0af"]},
        {"name": "Supergiant", "slug": "supergiant", "threshold": 30_000, "colors": ["#42b534"]},
        {"name": "Nebula", "slug": "nebula", "threshold": 100_000, "colors": ["#926ef5", "#3fbe39"]},
        {"name": "Magnetar", "slug": "magnetar", "threshold": 200_000, "colors": ["#f225fe", "#4e3ffd"]},
        {"name": "Supernova", "slug": "supernova", "threshold": 350_000, "colors": ["#fc378e", "#2c9bac", "#821fc3"]},
        {"name": "Quasar", "slug": "quasar", "threshold": 500_000, "colors": ["#fd7022", "#feb702", "#fc08d5"]},
    )

    def __init__(self, bus: EventBus, creds: CredentialsStore, badge_studio: BadgeStudioController) -> None:
        self.bus = bus
        self.creds = creds
        self.badge_studio = badge_studio
        self._lock = threading.RLock()
        self._cached_balance: int | None = None
        self._cached_balance_ts: float = 0.0
        self._cached_badge: dict[str, Any] | None = None
        self._cached_badge_ts: float = 0.0
        self._history: list[dict[str, Any]] = []
        self._rollout_gated: bool = False

    def invalidate_cache(self, clear_history: bool = False) -> None:
        with self._lock:
            self._cached_balance = None
            self._cached_balance_ts = 0.0
            self._cached_badge = None
            self._cached_badge_ts = 0.0
            self._rollout_gated = False
            if clear_history:
                self._history.clear()

    def _build_headers(self, tok: str, cookie: str = "", with_json: bool = False) -> dict[str, str]:
        headers = {
            "accept": "*/*",
            "accept-language": "en-US",
            "authorization": tok,
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
            "user-agent": _shared_user_agent(),
            "x-debug-options": "bugReporterEnabled",
            "x-discord-locale": "en-US",
            "x-super-properties": _shared_super_props(),
        }
        if cookie:
            headers["cookie"] = cookie
        if with_json:
            headers["content-type"] = "application/json"
        return headers

    def _fetch_balance(self, tok: str, cookie: str, force: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            if not force and self._cached_balance is not None and (now - self._cached_balance_ts) < 20.0:
                return {"ok": True, "balance": self._cached_balance, "cached": True, "error": "", "token_invalid": False}
        headers = self._build_headers(tok, cookie=cookie)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.ORB_BALANCE_URL,
            method="GET",
            headers=headers,
            token=tok,
            timeout=12,
        )
        detail = ""
        parsed: dict[str, Any] = {}
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(obj, dict):
                parsed = obj
                detail = str(obj.get("message") or "").strip()
        except Exception:
            pass

        if 200 <= status < 300 and "balance" in parsed:
            bal = max(0, int(parsed.get("balance") or 0))
            with self._lock:
                self._cached_balance = bal
                self._cached_balance_ts = time.time()
            return {"ok": True, "balance": bal, "cached": False, "error": "", "token_invalid": False, "status": status}

        err_msg = _friendly_discord_error(status, "Orb balance", detail)
        return {
            "ok": False,
            "balance": self._cached_balance,
            "cached": False,
            "error": err_msg,
            "token_invalid": (status == 401),
            "rate_limited": (status == 429),
            "status": status,
        }

    def _fetch_void_badge(self, tok: str, cookie: str, force: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            if not force and self._cached_badge is not None and (now - self._cached_badge_ts) < 25.0:
                return {**self._cached_badge, "cached": True}

        headers = self._build_headers(tok, cookie=cookie)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.BADGES_URL,
            method="GET",
            headers=headers,
            token=tok,
            timeout=12,
        )
        detail = ""
        data: Any = None
        try:
            data = json.loads(raw.decode("utf-8", errors="replace")) if raw else None
            if isinstance(data, dict) and data.get("message"):
                detail = str(data.get("message")).strip()
        except Exception:
            pass

        if not (200 <= status < 300):
            err_msg = _friendly_discord_error(status, "Void badge progress", detail)
            return {
                "ok": False,
                "thrown": None,
                "found": False,
                "hidden": False,
                "info_label": "",
                "current_tier_key": None,
                "next_tier_key": None,
                "error": err_msg,
                "token_invalid": (status == 401),
                "rate_limited": (status == 429),
                "status": status,
            }

        badges_list: list[Any] = []
        if isinstance(data, list):
            badges_list = data
        elif isinstance(data, dict) and isinstance(data.get("badges"), list):
            badges_list = data["badges"]

        row = next((b for b in badges_list if isinstance(b, dict) and b.get("badge_id") == self.ORB_VOID_BADGE_ID), None)
        if not row:
            result = {
                "ok": True,
                "thrown": 0,
                "found": False,
                "hidden": False,
                "info_label": "Not unlocked yet",
                "current_tier_key": None,
                "next_tier_key": None,
                "error": "",
                "token_invalid": False,
                "rate_limited": False,
                "status": status,
            }
        else:
            progress = row.get("progress") if isinstance(row.get("progress"), list) else []
            thrown_val: int | None = None
            try:
                if progress and isinstance(progress[0], dict) and progress[0].get("current") is not None:
                    thrown_val = max(0, int(float(progress[0]["current"])))
            except (TypeError, ValueError):
                thrown_val = None
            result = {
                "ok": True,
                "thrown": thrown_val if thrown_val is not None else 0,
                "found": True,
                "hidden": bool(row.get("hidden")),
                "info_label": str(row.get("info_label") or ""),
                "current_tier_key": row.get("current_tier"),
                "next_tier_key": row.get("next_tier"),
                "error": "",
                "token_invalid": False,
                "rate_limited": False,
                "status": status,
            }

        with self._lock:
            self._cached_badge = result
            self._cached_badge_ts = time.time()
        return {**result, "cached": False}

    def _enrich_tiers(self, balance: int | None, thrown: int) -> dict[str, Any]:
        bal = max(0, int(balance)) if balance is not None else 0
        total = bal + thrown
        current_tier = next((t for t in reversed(self.TIERS) if thrown >= t["threshold"]), None)
        next_tier = next((t for t in self.TIERS if thrown < t["threshold"]), None)
        best_affordable = next((t for t in reversed(self.TIERS) if thrown < t["threshold"] <= total), None)
        upcoming_tier = next((t for t in self.TIERS if t["threshold"] > total), None)

        tiers_out: list[dict[str, Any]] = []
        for idx, t in enumerate(self.TIERS):
            th = t["threshold"]
            unlocked = thrown >= th
            is_current = current_tier is not None and current_tier["slug"] == t["slug"]
            is_next = next_tier is not None and next_tier["slug"] == t["slug"]
            needed = max(0, th - thrown)
            affordable = (not unlocked) and (balance is not None) and (bal >= needed)
            tiers_out.append({
                "index": idx + 1,
                "name": t["name"],
                "slug": t["slug"],
                "threshold": th,
                "colors": t["colors"],
                "asset": f"/assets/orb-void/{t['slug']}.svg",
                "unlocked": unlocked,
                "is_current": is_current,
                "is_next": is_next,
                "affordable": affordable,
                "needed": needed,
                "shortfall": max(0, th - total),
            })

        return {
            "current_tier": next((x for x in tiers_out if x["is_current"]), None),
            "next_tier": next((x for x in tiers_out if x["is_next"]), None),
            "best_affordable_tier": next((x for x in tiers_out if best_affordable and x["slug"] == best_affordable["slug"]), None),
            "upcoming_tier": next((x for x in tiers_out if upcoming_tier and x["slug"] == upcoming_tier["slug"]), None),
            "tiers": tiers_out,
        }

    def get_status(self, force: bool = False, scope: str = "all") -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()

        if not tok:
            enriched = self._enrich_tiers(None, 0)
            return {
                "ok": True,
                "has_token": False,
                "token_invalid": False,
                "rate_limited": False,
                "rollout_gated": False,
                "rollout_note": self.ROLLOUT_NOTE,
                "sink_id": self.ORB_VOID_SINK_ID,
                "badge_id": self.ORB_VOID_BADGE_ID,
                "balance": None,
                "balance_ok": False,
                "balance_error": "",
                "balance_status": 0,
                "thrown": 0,
                "badge_ok": False,
                "badge_found": False,
                "badge_hidden": False,
                "badge_info_label": "",
                "badge_error": "",
                "badge_status": 0,
                "synced_at": int(time.time()),
                "history": list(self._history),
                **enriched,
            }

        force_bal = force and scope in ("all", "balance")
        force_badge = force and scope in ("all", "badge")

        bal_res = self._fetch_balance(tok, cookie, force=force_bal)
        badge_res = self._fetch_void_badge(tok, cookie, force=force_badge)

        token_invalid = bool(bal_res.get("token_invalid") or badge_res.get("token_invalid"))
        rate_limited = bool(bal_res.get("rate_limited") or badge_res.get("rate_limited"))
        balance_val = bal_res.get("balance")
        thrown_val = int(badge_res.get("thrown") or 0)
        enriched = self._enrich_tiers(balance_val, thrown_val)

        return {
            "ok": True,
            "has_token": True,
            "token_invalid": token_invalid,
            "rate_limited": rate_limited,
            "rollout_gated": self._rollout_gated,
            "rollout_note": self.ROLLOUT_NOTE,
            "sink_id": self.ORB_VOID_SINK_ID,
            "badge_id": self.ORB_VOID_BADGE_ID,
            "balance": balance_val,
            "balance_ok": bool(bal_res.get("ok")),
            "balance_error": str(bal_res.get("error") or ""),
            "balance_status": int(bal_res.get("status") or 0),
            "thrown": thrown_val,
            "badge_ok": bool(badge_res.get("ok")),
            "badge_found": bool(badge_res.get("found")),
            "badge_hidden": bool(badge_res.get("hidden")),
            "badge_info_label": str(badge_res.get("info_label") or ""),
            "badge_error": str(badge_res.get("error") or ""),
            "badge_status": int(badge_res.get("status") or 0),
            "synced_at": int(time.time()),
            "history": list(self._history),
            **enriched,
        }

    def throw_orbs(self, quantity: int, confirm: bool = False) -> dict[str, Any]:
        from datetime import datetime, timezone

        if not confirm:
            return {"ok": False, "error": "Confirmation required before throwing Orbs into the Void."}
        try:
            amount = int(quantity)
        except (TypeError, ValueError):
            return {"ok": False, "error": "Enter a positive whole number of Orbs."}
        if amount <= 0:
            return {"ok": False, "error": "Enter a positive whole number of Orbs."}

        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "Main Discord token is required (configure in Configuration)."}

        rl_snap = RATE_LIMITER.stats_snapshot()
        if rl_snap.get("global_paused"):
            return {"ok": False, "error": "Paused by Rate Guard. Please wait for cooldown."}

        bal_res = self._fetch_balance(tok, cookie, force=True)
        if bal_res.get("token_invalid"):
            return {"ok": False, "has_token": True, "token_invalid": True, "error": bal_res.get("error") or "Token invalid."}
        if bal_res.get("ok") and bal_res.get("balance") is not None and amount > int(bal_res["balance"]):
            return {
                "ok": False,
                "has_token": True,
                "error": f"Insufficient balance. You only have {int(bal_res['balance']):,} Orbs available.",
            }

        payload = {
            "sink_id": self.ORB_VOID_SINK_ID,
            "quantity": amount,
            "batch_timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }
        headers = self._build_headers(tok, cookie=cookie, with_json=True)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.ORB_VOID_URL,
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            token=tok,
            timeout=15,
        )

        detail = ""
        retry_after = None
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(parsed, dict):
                detail = str(parsed.get("message") or "").strip()
                retry_after = parsed.get("retry_after")
        except Exception:
            detail = raw.decode("utf-8", errors="replace").strip()[:200] if raw else ""

        ts_label = time.strftime("%H:%M:%S")
        if 200 <= status < 300:
            self._rollout_gated = False
            msg = f"Sent {amount:,} Orbs into the Void."
            self.bus.emit_log("orb-void", "ok", "orb-void", msg)
            with self._lock:
                self._history.insert(0, {
                    "time": ts_label,
                    "amount": amount,
                    "status": status,
                    "ok": True,
                    "message": msg,
                })
                self._history = self._history[:20]
            self.invalidate_cache(clear_history=False)
            self.badge_studio.invalidate_cache()
            refreshed = self.get_status(force=True, scope="all")
            refreshed["ok"] = True
            refreshed["message"] = msg
            refreshed["http_status"] = status
            return refreshed

        if status in (403, 404):
            self._rollout_gated = True
            msg = f"{self.ROLLOUT_NOTE} (HTTP {status}{f': {detail}' if detail else ''})"
        elif status == 400:
            msg = f"HTTP 400{f' ({detail})' if detail else ''}. ORB_VOID_SINK_ID may have changed or expired."
        elif status == 401:
            msg = _friendly_discord_error(status, "Orb Void", detail)
        elif status == 429:
            wait = f" Try again in {retry_after}s." if retry_after else ""
            msg = f"HTTP 429 rate limited.{wait}"
        else:
            msg = _friendly_discord_error(status, "Orb Void", detail)

        self.bus.emit_log("orb-void", "error", "orb-void", f"Throw {amount:,} Orbs failed: {msg}")
        with self._lock:
            self._history.insert(0, {
                "time": ts_label,
                "amount": amount,
                "status": status,
                "ok": False,
                "message": msg,
            })
            self._history = self._history[:20]
        return {
            "ok": False,
            "has_token": True,
            "token_invalid": (status == 401),
            "rollout_gated": status in (403, 404),
            "http_status": status,
            "error": msg,
            "history": list(self._history),
        }


class QuestsController:
    """Discord Quests discovery, enrollment, and safe paced / real-client finisher."""

    QUESTS_ME_URL = "https://discord.com/api/v9/quests/@me"
    QUEST_CDN = "https://cdn.discordapp.com/quests"
    SUPPORTED_TASKS = (
        "WATCH_VIDEO",
        "WATCH_VIDEO_ON_MOBILE",
        "PLAY_ON_DESKTOP",
        "STREAM_ON_DESKTOP",
        "PLAY_ACTIVITY",
    )

    def __init__(
        self,
        bus: EventBus,
        creds: CredentialsStore,
        games: GamesController,
        orb_void: OrbVoidController,
    ) -> None:
        self.bus = bus
        self.creds = creds
        self.games = games
        self.orb_void = orb_void
        self._lock = threading.RLock()
        self._cached_payload: dict[str, Any] | None = None
        self._cached_ts: float = 0.0
        self._cached_premium_type: int | None = None
        self._cached_total_completed: int | None = None
        self._raw_quests: dict[str, dict[str, Any]] = {}
        self._stop_event = threading.Event()
        self._worker_thread: threading.Thread | None = None
        self._active_job: dict[str, Any] | None = None

    def invalidate_cache(self) -> None:
        with self._lock:
            self._cached_payload = None
            self._cached_ts = 0.0
            self._cached_premium_type = None
            self._cached_total_completed = None
            self._raw_quests.clear()

    def _fetch_total_completed_badge(self, tok: str, cookie: str, force: bool = False) -> int | None:
        import re

        with self._lock:
            if not force and self._cached_total_completed is not None:
                return self._cached_total_completed
        try:
            headers = self._build_headers(tok, cookie=cookie)
            status, raw, _ = RATE_LIMITER.request_bytes(
                "https://discord.com/api/v9/users/@me/badges",
                method="GET",
                headers=headers,
                token=tok,
                timeout=12,
            )
            if 200 <= status < 300 and raw:
                data = json.loads(raw.decode("utf-8", errors="replace"))
                rows = data if isinstance(data, list) else (data.get("badges", []) if isinstance(data, dict) else [])
                row = next((r for r in rows if isinstance(r, dict) and r.get("badge_id") == 14), None)
                if row:
                    m = re.search(r"(\d[\d,]*)", str(row.get("info_label") or ""))
                    if m:
                        val = int(m.group(1).replace(",", ""))
                        with self._lock:
                            self._cached_total_completed = val
                        return val
        except Exception:
            pass
        return self._cached_total_completed

    def _fetch_premium_type(self, tok: str, cookie: str, force: bool = False) -> int:
        with self._lock:
            if not force and self._cached_premium_type is not None:
                return self._cached_premium_type
        try:
            headers = self._build_headers(tok, cookie=cookie)
            status, raw, _ = RATE_LIMITER.request_bytes(
                "https://discord.com/api/v9/users/@me",
                method="GET",
                headers=headers,
                token=tok,
                timeout=10,
            )
            if 200 <= status < 300 and raw:
                obj = json.loads(raw.decode("utf-8", errors="replace"))
                if isinstance(obj, dict):
                    ptype = int(obj.get("premium_type") or 0)
                    with self._lock:
                        self._cached_premium_type = ptype
                    return ptype
        except Exception:
            pass
        return 0

    def _build_headers(self, tok: str, cookie: str = "", with_json: bool = False) -> dict[str, str]:
        headers = {
            "accept": "*/*",
            "accept-language": "en-US",
            "authorization": tok,
            "origin": "https://discord.com",
            "referer": "https://discord.com/quest-home",
            "user-agent": _shared_user_agent(),
            "x-debug-options": "bugReporterEnabled",
            "x-discord-locale": "en-US",
            "x-super-properties": _shared_super_props(),
        }
        if cookie:
            headers["cookie"] = cookie
        if with_json:
            headers["content-type"] = "application/json"
        return headers

    def _asset_url(self, quest_id: str, asset_name: Any) -> str:
        s = str(asset_name or "").strip()
        if not s or s.upper() == "PLACEHOLDER":
            return ""
        if s.startswith("http://") or s.startswith("https://"):
            return s
        clean = s.lstrip("/")
        if clean.startswith("quests/"):
            return f"https://cdn.discordapp.com/{clean}"
        return f"{self.QUEST_CDN}/{quest_id}/{clean}"

    def _parse_iso_ts(self, raw: Any) -> float:
        from datetime import datetime

        s = str(raw or "").strip()
        if not s:
            return 0.0
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except Exception:
            return 0.0

    def _normalize_quest(self, q: dict[str, Any], now_ts: float) -> dict[str, Any] | None:
        qid = str(q.get("id") or "").strip()
        if not qid:
            return None
        cfg = q.get("config") if isinstance(q.get("config"), dict) else {}
        msgs = cfg.get("messages") if isinstance(cfg.get("messages"), dict) else {}
        assets = cfg.get("assets") if isinstance(cfg.get("assets"), dict) else {}
        app_info = cfg.get("application") if isinstance(cfg.get("application"), dict) else {}
        user_status = q.get("user_status") if isinstance(q.get("user_status"), dict) else (
            q.get("userStatus") if isinstance(q.get("userStatus"), dict) else {}
        )

        task_cfg = cfg.get("task_config_v2") if isinstance(cfg.get("task_config_v2"), dict) else (
            cfg.get("task_config") if isinstance(cfg.get("task_config"), dict) else (
                cfg.get("taskConfigV2") if isinstance(cfg.get("taskConfigV2"), dict) else (
                    cfg.get("taskConfig") if isinstance(cfg.get("taskConfig"), dict) else {}
                )
            )
        )
        tasks_map = task_cfg.get("tasks") if isinstance(task_cfg.get("tasks"), dict) else {}
        progress_map = user_status.get("progress") if isinstance(user_status.get("progress"), dict) else {}

        primary_task = ""
        task_target = 0
        task_progress = 0.0
        task_app_id = str(app_info.get("id") or "").strip()
        for tname in self.SUPPORTED_TASKS:
            if isinstance(tasks_map.get(tname), dict):
                td = tasks_map[tname]
                primary_task = tname
                task_target = int(td.get("target") or 0)
                if not task_app_id:
                    apps_list = td.get("applications")
                    if isinstance(apps_list, list) and apps_list and isinstance(apps_list[0], dict):
                        task_app_id = str(apps_list[0].get("id") or "").strip()
                p_entry = progress_map.get(tname)
                if isinstance(p_entry, dict) and p_entry.get("value") is not None:
                    try:
                        task_progress = max(0.0, float(p_entry.get("value") or 0.0))
                    except Exception:
                        task_progress = 0.0
                break
        if not primary_task and tasks_map:
            first_key = next(iter(tasks_map.keys()), "")
            primary_task = str(first_key)
            td = tasks_map.get(first_key) if isinstance(tasks_map.get(first_key), dict) else {}
            task_target = int(td.get("target") or 0)

        # Fallback for config v1 streamProgressSeconds
        if task_progress <= 0 and user_status.get("stream_progress_seconds"):
            try:
                task_progress = max(0.0, float(user_status.get("stream_progress_seconds") or 0.0))
            except Exception:
                pass

        # Rewards extraction
        rewards_cfg = cfg.get("rewards_config") if isinstance(cfg.get("rewards_config"), dict) else (
            cfg.get("rewardsConfig") if isinstance(cfg.get("rewardsConfig"), dict) else {}
        )
        rewards_list = rewards_cfg.get("rewards") if isinstance(rewards_cfg.get("rewards"), list) else []
        orb_amount = 0
        reward_name = ""
        reward_type = 0
        reward_asset = ""
        reward_desc = ""
        for rw in rewards_list:
            if not isinstance(rw, dict):
                continue
            rtype = int(rw.get("type") or 0)
            rqty = int(rw.get("orb_quantity") or rw.get("quantity") or 0)
            r_msgs = rw.get("messages") if isinstance(rw.get("messages"), dict) else {}
            if rtype == 4 or rw.get("orb_quantity"):
                reward_type = 4
                orb_amount = max(orb_amount, rqty)
                if not reward_name:
                    reward_name = f"Claim {orb_amount:,} Orbs" if orb_amount > 0 else str(r_msgs.get("name") or "Discord Orbs")
                if not reward_desc:
                    reward_desc = str(r_msgs.get("name_with_article") or r_msgs.get("name") or "")
            elif not reward_name:
                reward_type = rtype
                reward_name = str(r_msgs.get("name") or "Quest Reward")
                reward_desc = str(r_msgs.get("name_with_article") or "")
                rw_asset = rw.get("asset") or assets.get("reward_image") or ""
                reward_asset = self._asset_url(qid, rw_asset)

        if orb_amount > 0 and not reward_asset:
            reward_asset = "/assets/orb.svg"
        if not reward_asset:
            reward_asset = self._asset_url(qid, assets.get("game_tile") or assets.get("hero") or "")

        expires_raw = cfg.get("expires_at") or cfg.get("expiresAt") or ""
        expires_ts = self._parse_iso_ts(expires_raw)
        expired = bool(expires_ts > 0 and expires_ts <= now_ts)

        enrolled_raw = user_status.get("enrolled_at") or user_status.get("enrolledAt") or ""
        completed_raw = user_status.get("completed_at") or user_status.get("completedAt") or ""
        claimed_raw = user_status.get("claimed_at") or user_status.get("claimedAt") or ""

        enrolled = bool(enrolled_raw)
        completed = bool(completed_raw) or (task_target > 0 and task_progress >= task_target)
        claimed = bool(claimed_raw)

        quest_name = str(msgs.get("quest_name") or msgs.get("questName") or app_info.get("name") or "Discord Quest")
        game_title = str(msgs.get("game_title") or msgs.get("gameTitle") or app_info.get("name") or quest_name)
        publisher = str(msgs.get("game_publisher") or msgs.get("gamePublisher") or "Discord Partner")
        subtitle = str(
            msgs.get("reward_description")
            or msgs.get("task_description")
            or reward_desc
            or ""
        )
        if not subtitle and primary_task:
            mins = max(1, round(task_target / 60)) if task_target >= 60 else task_target
            unit = "min" if task_target >= 60 else "sec"
            if primary_task in ("WATCH_VIDEO", "WATCH_VIDEO_ON_MOBILE"):
                subtitle = f"Watch the video for {mins} {unit} to earn your reward."
            elif primary_task == "PLAY_ON_DESKTOP":
                subtitle = f"Play {game_title} for {mins} {unit} with Discord Desktop open."
            elif primary_task == "STREAM_ON_DESKTOP":
                subtitle = f"Stream {game_title} in a voice channel for {mins} {unit} with 1+ viewer."
            elif primary_task == "PLAY_ACTIVITY":
                subtitle = f"Play the {game_title} activity for {mins} {unit}."

        hero_url = (
            self._asset_url(qid, assets.get("hero"))
            or self._asset_url(qid, assets.get("quest_bar_hero"))
            or self._asset_url(qid, assets.get("game_tile_dark"))
            or self._asset_url(qid, assets.get("game_tile_light"))
            or self._asset_url(qid, assets.get("game_tile"))
        )
        logo_url = (
            self._asset_url(qid, assets.get("logotype_dark"))
            or self._asset_url(qid, assets.get("logotype_light"))
            or self._asset_url(qid, assets.get("logotype"))
        )
        colors = cfg.get("colors") if isinstance(cfg.get("colors"), dict) else {}
        primary_color = str(colors.get("primary") or "#5865f2")
        secondary_color = str(colors.get("secondary") or "#10b981")

        # Short expiry label (MM/DD) and claimed label (MM/DD/YY)
        ends_label = ""
        if expires_ts > 0:
            t_struct = time.localtime(expires_ts)
            ends_label = f"{t_struct.tm_mon}/{t_struct.tm_mday}"
        claimed_label = ""
        claimed_ts = self._parse_iso_ts(claimed_raw)
        if claimed_ts > 0:
            ct = time.localtime(claimed_ts)
            claimed_label = f"{ct.tm_mon}/{ct.tm_mday}/{str(ct.tm_year)[-2:]}"

        return {
            "id": qid,
            "name": quest_name,
            "game_title": game_title,
            "publisher": publisher,
            "subtitle": subtitle,
            "task_type": primary_task,
            "supported": primary_task in self.SUPPORTED_TASKS,
            "application_id": task_app_id,
            "target_seconds": task_target,
            "progress_seconds": min(float(task_target) if task_target > 0 else task_progress, task_progress),
            "enrolled": enrolled,
            "enrolled_at": str(enrolled_raw),
            "completed": completed,
            "completed_at": str(completed_raw),
            "claimed": claimed,
            "claimed_at": str(claimed_raw),
            "expired": expired,
            "expires_at": str(expires_raw),
            "expires_ts": expires_ts,
            "ends_label": ends_label,
            "claimed_label": claimed_label,
            "reward_type": reward_type,
            "reward_name": reward_name or "Quest Reward",
            "reward_asset": reward_asset,
            "orb_amount": orb_amount,
            "hero_url": hero_url,
            "logo_url": logo_url,
            "primary_color": primary_color,
            "secondary_color": secondary_color,
            "featured": bool(q.get("preview") or False),
            "cta_url": str(cfg.get("cta_config", {}).get("link") or "") if isinstance(cfg.get("cta_config"), dict) else "",
        }

    def get_active_job(self) -> dict[str, Any] | None:
        with self._lock:
            return dict(self._active_job) if self._active_job else None

    def get_quests(self, force: bool = False) -> dict[str, Any]:
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()

        if not tok:
            return {
                "ok": True,
                "has_token": False,
                "token_invalid": False,
                "error": "",
                "orb_balance": None,
                "quests": [],
                "counts": {"available": 0, "enrolled": 0, "claimed": 0, "total": 0},
                "active_job": self.get_active_job(),
                "synced_at": int(time.time()),
            }

        now = time.time()
        with self._lock:
            if not force and self._cached_payload is not None and (now - self._cached_ts) < 25.0:
                out = dict(self._cached_payload)
                out["active_job"] = self.get_active_job()
                return out

        headers = self._build_headers(tok, cookie=cookie)
        status, raw, _ = RATE_LIMITER.request_bytes(
            self.QUESTS_ME_URL,
            method="GET",
            headers=headers,
            token=tok,
            timeout=15,
        )
        detail = ""
        parsed: dict[str, Any] = {}
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(obj, dict):
                parsed = obj
                detail = str(obj.get("message") or "").strip()
        except Exception:
            pass

        if not (200 <= status < 300):
            err_msg = _friendly_discord_error(status, "Quests", detail)
            return {
                "ok": False,
                "has_token": True,
                "token_invalid": (status == 401),
                "rate_limited": (status == 429),
                "http_status": status,
                "error": err_msg,
                "orb_balance": self.orb_void._cached_balance,
                "quests": [],
                "counts": {"available": 0, "enrolled": 0, "claimed": 0, "total": 0},
                "active_job": self.get_active_job(),
                "synced_at": int(time.time()),
            }

        raw_list = parsed.get("quests") if isinstance(parsed.get("quests"), list) else []
        premium_type = self._fetch_premium_type(tok, cookie, force=force)
        has_nitro_boost = (premium_type == 2)
        orb_mult = 1.2 if has_nitro_boost else 1.0
        now_ts = time.time()
        quests_out: list[dict[str, Any]] = []
        raw_map: dict[str, dict[str, Any]] = {}
        for item in raw_list:
            if not isinstance(item, dict):
                continue
            norm = self._normalize_quest(item, now_ts)
            if not norm:
                continue
            # Keep active/enrolled/claimed; drop expired unclaimed quests
            if norm["expired"] and not norm["claimed"]:
                continue
            base_orbs = int(norm.get("orb_amount") or 0)
            norm["base_orb_amount"] = base_orbs
            norm["nitro_bonus"] = bool(has_nitro_boost and base_orbs > 0)
            if has_nitro_boost and base_orbs > 0:
                boosted = int(round(base_orbs * orb_mult))
                norm["orb_amount"] = boosted
                norm["reward_name"] = f"{boosted:,} Orbs" if norm["claimed"] else f"Claim {boosted:,} Orbs"
            elif base_orbs > 0 and norm["claimed"]:
                norm["reward_name"] = f"{base_orbs:,} Orbs"
            raw_map[norm["id"]] = item
            quests_out.append(norm)

        # Fetch orb balance softly using existing cached helper
        orb_bal = self.orb_void._cached_balance
        if orb_bal is None or force:
            try:
                bal_res = self.orb_void._fetch_balance(tok, cookie, force=force)
                if bal_res.get("ok"):
                    orb_bal = bal_res.get("balance")
            except Exception:
                pass

        total_completed = self._fetch_total_completed_badge(tok, cookie, force=force)

        counts = {
            "available": sum(1 for x in quests_out if not x["claimed"] and not x["expired"]),
            "enrolled": sum(1 for x in quests_out if x["enrolled"] and not x["completed"] and not x["claimed"] and not x["expired"]),
            "claimed": sum(1 for x in quests_out if x["claimed"]),
            "total": len(quests_out),
        }

        # Keep active_job progress in sync with live Discord /quests/@me response
        with self._lock:
            if self._active_job:
                aj_id = str(self._active_job.get("quest_id") or "")
                matched = next((x for x in quests_out if x["id"] == aj_id), None)
                if matched:
                    live_prog = float(matched.get("progress_seconds") or 0.0)
                    prev_prog = float(self._active_job.get("progress") or 0.0)
                    self._active_job["progress"] = max(prev_prog, live_prog)
                    tgt = int(matched.get("target_seconds") or self._active_job.get("target") or 0)
                    self._active_job["target"] = tgt
                    if matched.get("completed") or matched.get("claimed"):
                        if self._active_job.get("running") and self._active_job.get("task_type") == "PLAY_ON_DESKTOP":
                            try:
                                self.games.stop()
                            except Exception:
                                pass
                        self._active_job["running"] = False
                        self._active_job["progress"] = float(tgt) if tgt > 0 else live_prog
                        self._active_job["status_text"] = "Completed! Ready to claim reward."
                    elif self._active_job.get("task_type") == "PLAY_ON_DESKTOP" and self._active_job.get("running"):
                        pct_live = int(round((self._active_job["progress"] / max(1, tgt)) * 100)) if tgt > 0 else 0
                        self._active_job["status_text"] = (
                            f"Desktop Stand-In active · {int(self._active_job['progress'])}/{tgt}s ({pct_live}%) synced from Discord"
                        )

        payload = {
            "ok": True,
            "has_token": True,
            "token_invalid": False,
            "rate_limited": False,
            "error": "",
            "orb_balance": orb_bal,
            "total_quests_completed": total_completed,
            "has_nitro_boost": has_nitro_boost,
            "orb_multiplier": orb_mult,
            "quests": quests_out,
            "counts": counts,
            "active_job": self.get_active_job(),
            "synced_at": int(time.time()),
        }
        with self._lock:
            self._raw_quests = raw_map
            self._cached_payload = dict(payload)
            self._cached_ts = time.time()
        return payload

    def enroll_quest(
        self,
        quest_id: str,
        captcha_key: str = "",
        captcha_rqtoken: str = "",
    ) -> dict[str, Any]:
        qid = str(quest_id or "").strip()
        if not qid:
            return {"ok": False, "error": "quest_id is required."}
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "Main Discord token is required."}

        url = f"https://discord.com/api/v9/quests/{qid}/enroll"
        headers = self._build_headers(tok, cookie=cookie, with_json=True)
        if captcha_key:
            headers["x-captcha-key"] = captcha_key
        if captcha_rqtoken:
            headers["x-captcha-rqtoken"] = captcha_rqtoken
        payload = {"location": 11, "is_targeted": False, "metadata_raw": None}
        status, raw, _ = RATE_LIMITER.request_bytes(
            url,
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            token=tok,
            timeout=15,
        )
        parsed: dict[str, Any] = {}
        detail = ""
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(obj, dict):
                parsed = obj
                detail = str(obj.get("message") or "").strip()
        except Exception:
            pass

        if 200 <= status < 300:
            self.bus.emit_log("quests", "ok", "quests", f"Accepted quest {qid}")
            self.invalidate_cache()
            res = self.get_quests(force=True)
            res["message"] = "Quest accepted! Ready to start."
            return res

        if parsed.get("captcha_key") or parsed.get("captcha_sitekey"):
            return {
                "ok": False,
                "captcha_required": True,
                "captcha_sitekey": str(parsed.get("captcha_sitekey") or ""),
                "captcha_rqdata": str(parsed.get("captcha_rqdata") or ""),
                "captcha_rqtoken": str(parsed.get("captcha_rqtoken") or ""),
                "error": "Complete the captcha popup to accept this quest.",
            }
        err_msg = _friendly_discord_error(status, "Accept quest", detail)
        self.bus.emit_log("quests", "error", "quests", f"Accept quest failed: {err_msg}")
        return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": err_msg}

    def claim_reward(
        self,
        quest_id: str,
        captcha_key: str = "",
        captcha_rqtoken: str = "",
    ) -> dict[str, Any]:
        qid = str(quest_id or "").strip()
        if not qid:
            return {"ok": False, "error": "quest_id is required."}
        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()
        if not tok:
            return {"ok": False, "has_token": False, "error": "Main Discord token is required."}

        url = f"https://discord.com/api/v9/quests/{qid}/claim-reward"
        headers = self._build_headers(tok, cookie=cookie, with_json=True)
        if captcha_key:
            headers["x-captcha-key"] = captcha_key
        if captcha_rqtoken:
            headers["x-captcha-rqtoken"] = captcha_rqtoken
        payload = {"platform": 0, "location": 11, "is_targeted": False, "metadata_raw": None}
        status, raw, _ = RATE_LIMITER.request_bytes(
            url,
            method="POST",
            headers=headers,
            data=json.dumps(payload).encode("utf-8"),
            token=tok,
            timeout=15,
        )
        parsed: dict[str, Any] = {}
        detail = ""
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
            if isinstance(obj, dict):
                parsed = obj
                detail = str(obj.get("message") or "").strip()
        except Exception:
            pass

        if 200 <= status < 300:
            self.bus.emit_log("quests", "ok", "quests", f"Claimed reward for quest {qid}")
            self.invalidate_cache()
            self.orb_void.invalidate_cache(clear_history=False)
            res = self.get_quests(force=True)
            res["message"] = "Quest reward claimed!"
            return res

        if parsed.get("captcha_key") or parsed.get("captcha_sitekey"):
            return {
                "ok": False,
                "captcha_required": True,
                "captcha_sitekey": str(parsed.get("captcha_sitekey") or ""),
                "captcha_rqdata": str(parsed.get("captcha_rqdata") or ""),
                "captcha_rqtoken": str(parsed.get("captcha_rqtoken") or ""),
                "error": "Complete the captcha popup to claim this reward.",
            }
        err_msg = _friendly_discord_error(status, "Claim reward", detail)
        return {"ok": False, "has_token": True, "token_invalid": (status == 401), "error": err_msg}

    def stop_active(self) -> dict[str, Any]:
        self._stop_event.set()
        with self._lock:
            job = self._active_job
            if job and job.get("task_type") == "PLAY_ON_DESKTOP":
                try:
                    self.games.stop()
                except Exception:
                    pass
            if job:
                job["running"] = False
                job["status_text"] = "Stopped by user."
        self.bus.emit_log("quests", "info", "quests", "Stopped active quest runner.")
        return {"ok": True, "message": "Quest runner stopped.", "active_job": self.get_active_job()}

    def start_quest(self, quest_id: str, channel_id: str = "") -> dict[str, Any]:
        import random

        qid = str(quest_id or "").strip()
        if not qid:
            return {"ok": False, "error": "quest_id is required."}

        data = self.get_quests(force=False)
        if not data.get("has_token"):
            return {"ok": False, "error": "Main Discord token is required."}
        quest = next((x for x in (data.get("quests") or []) if x["id"] == qid), None)
        if not quest:
            data = self.get_quests(force=True)
            quest = next((x for x in (data.get("quests") or []) if x["id"] == qid), None)
        if not quest:
            return {"ok": False, "error": "Quest not found. Refresh quests and try again."}
        if not quest["enrolled"]:
            return {"ok": False, "error": "Accept this quest first before starting."}
        if quest["completed"] or quest["claimed"]:
            return {"ok": False, "error": "This quest is already completed."}

        task_type = str(quest["task_type"] or "")
        target = int(quest["target_seconds"] or 0)
        done = float(quest["progress_seconds"] or 0.0)
        app_id = str(quest.get("application_id") or "").strip()

        # Stop any prior worker cleanly
        with self._lock:
            if self._worker_thread and self._worker_thread.is_alive():
                return {"ok": False, "error": "Another quest is currently running. Stop it first."}

        # Real-client Stand-In path for PLAY_ON_DESKTOP (uses native Discord Desktop detection)
        if task_type == "PLAY_ON_DESKTOP":
            if not app_id:
                return {"ok": False, "error": "Quest is missing an application_id for Desktop Stand-In launch."}
            hours_needed = max(0.05, ((max(60.0, target - done)) + 60.0) / 3600.0)
            res = self.games.start_standins([app_id], hours=round(hours_needed, 2))
            if not res.get("ok"):
                return {"ok": False, "error": res.get("error") or "Failed to launch Desktop Stand-In."}
            with self._lock:
                self._active_job = {
                    "quest_id": qid,
                    "quest_name": quest["name"],
                    "task_type": task_type,
                    "running": True,
                    "progress": done,
                    "target": target,
                    "status_text": "Desktop Stand-In active. Keep Discord Desktop open to count real progress.",
                    "started_at": int(time.time()),
                }
            self.bus.emit_log("quests", "ok", "quests", f"Launched Desktop Stand-In for {quest['name']} ({app_id})")
            return {"ok": True, "mode": "standin", "message": "Launched harmless Desktop Stand-In. Keep Discord Desktop open!", "active_job": self.get_active_job()}

        if task_type == "STREAM_ON_DESKTOP":
            return {
                "ok": False,
                "manual_required": True,
                "error": "STREAM_ON_DESKTOP must be run in Discord Desktop: join a voice channel with 1+ viewer and stream any window while Discord detects the game.",
            }

        if task_type == "ACHIEVEMENT_IN_ACTIVITY":
            return {
                "ok": False,
                "manual_required": True,
                "error": "Open this quest in Discord Desktop/Web, click Launch Quest, and complete the quick in-activity step to unlock your reward.",
            }

        if task_type not in ("WATCH_VIDEO", "WATCH_VIDEO_ON_MOBILE", "PLAY_ACTIVITY"):
            return {
                "ok": False,
                "manual_required": True,
                "error": f"This quest type ({task_type.replace('_', ' ')}) must be completed directly in Discord Desktop/Web.",
            }

        sess = self.creds.read_session()
        tok = (sess.get("token") or "").strip()
        cookie = (sess.get("cookie") or "").strip()
        ch_id = str(channel_id or sess.get("last_channel_id") or "").strip()
        if task_type == "PLAY_ACTIVITY" and not ch_id:
            return {"ok": False, "error": "Select a voice channel in Streaming Studio (or enter a Channel ID) for PLAY_ACTIVITY heartbeats."}

        self._stop_event.clear()
        job_state = {
            "quest_id": qid,
            "quest_name": quest["name"],
            "task_type": task_type,
            "running": True,
            "progress": done,
            "target": target,
            "status_text": "Starting safe paced runner...",
            "started_at": int(time.time()),
        }
        with self._lock:
            self._active_job = job_state

        def _worker() -> None:
            current = done
            headers = self._build_headers(tok, cookie=cookie, with_json=True)
            try:
                if task_type in ("WATCH_VIDEO", "WATCH_VIDEO_ON_MOBILE"):
                    url = f"https://discord.com/api/v9/quests/{qid}/video-progress"
                    self.bus.emit_log("quests", "info", "quests", f"Started paced video watcher for {quest['name']} ({int(current)}/{target}s)")
                    while not self._stop_event.is_set() and current < target:
                        step = random.uniform(5.2, 7.8)
                        remaining = max(0.0, target - current)
                        wait_sec = min(step, remaining)
                        with self._lock:
                            if self._active_job:
                                self._active_job["progress"] = current
                                self._active_job["status_text"] = f"Watching safely... {int(current)}/{target}s (next ping in {wait_sec:.1f}s)"
                        if self._stop_event.wait(wait_sec):
                            break
                        next_ts = min(float(target), current + wait_sec + random.uniform(0.0, 0.35))
                        status, raw, _ = RATE_LIMITER.request_bytes(
                            url,
                            method="POST",
                            headers=headers,
                            data=json.dumps({"timestamp": round(next_ts, 3)}).encode("utf-8"),
                            token=tok,
                            timeout=12,
                        )
                        if 200 <= status < 300:
                            current = min(float(target), next_ts)
                            completed_now = False
                            try:
                                body_obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
                                completed_now = bool(body_obj.get("completed_at"))
                            except Exception:
                                pass
                            with self._lock:
                                if self._active_job:
                                    self._active_job["progress"] = current
                                    self._active_job["status_text"] = f"Synced {int(current)}/{target}s"
                            if completed_now or current >= target:
                                break
                        elif status == 429:
                            self._stop_event.wait(10.0)
                        elif status == 401:
                            with self._lock:
                                if self._active_job:
                                    self._active_job["status_text"] = "Token expired (HTTP 401)."
                            break
                        else:
                            with self._lock:
                                if self._active_job:
                                    self._active_job["status_text"] = f"HTTP {status} from video-progress"
                            self._stop_event.wait(6.0)

                    if not self._stop_event.is_set() and current >= target:
                        self.bus.emit_log("quests", "ok", "quests", f"Completed video quest: {quest['name']}!")
                        with self._lock:
                            if self._active_job:
                                self._active_job["progress"] = float(target)
                                self._active_job["status_text"] = "Completed! Refresh to claim reward."
                else:
                    # PLAY_ACTIVITY safe 20s heartbeat loop
                    url = f"https://discord.com/api/v9/quests/{qid}/heartbeat"
                    stream_key = f"call:{ch_id}:1"
                    self.bus.emit_log("quests", "info", "quests", f"Started PLAY_ACTIVITY heartbeat for {quest['name']}")
                    while not self._stop_event.is_set():
                        status, raw, _ = RATE_LIMITER.request_bytes(
                            url,
                            method="POST",
                            headers=headers,
                            data=json.dumps({"stream_key": stream_key, "terminal": False}).encode("utf-8"),
                            token=tok,
                            timeout=12,
                        )
                        if 200 <= status < 300:
                            try:
                                body_obj = json.loads(raw.decode("utf-8", errors="replace")) if raw else {}
                                prog_obj = (body_obj.get("progress") or {}).get("PLAY_ACTIVITY") or {}
                                current = float(prog_obj.get("value") or current)
                            except Exception:
                                pass
                            with self._lock:
                                if self._active_job:
                                    self._active_job["progress"] = current
                                    self._active_job["status_text"] = f"Activity heartbeat ok: {int(current)}/{target}s"
                            if target > 0 and current >= target:
                                RATE_LIMITER.request_bytes(
                                    url,
                                    method="POST",
                                    headers=headers,
                                    data=json.dumps({"stream_key": stream_key, "terminal": True}).encode("utf-8"),
                                    token=tok,
                                    timeout=12,
                                )
                                self.bus.emit_log("quests", "ok", "quests", f"Completed activity quest: {quest['name']}!")
                                with self._lock:
                                    if self._active_job:
                                        self._active_job["status_text"] = "Completed! Refresh to claim reward."
                                break
                        elif status == 401:
                            with self._lock:
                                if self._active_job:
                                    self._active_job["status_text"] = "Token expired (HTTP 401)."
                            break
                        if self._stop_event.wait(20.0):
                            break
            finally:
                with self._lock:
                    if self._active_job and self._active_job.get("quest_id") == qid:
                        self._active_job["running"] = False
                self.invalidate_cache()

        t = threading.Thread(target=_worker, name=f"quest-{qid}", daemon=True)
        with self._lock:
            self._worker_thread = t
        t.start()
        return {"ok": True, "mode": "worker", "message": f"Started safe finisher for {quest['name']}.", "active_job": self.get_active_job()}
