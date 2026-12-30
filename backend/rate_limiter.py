"""Centralized per-token & per-route Discord API rate-limit handler."""
from __future__ import annotations

import hashlib
import json
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Callable

_SNOWFLAKE_RE = re.compile(r"/\d{15,22}(?=/|$)")


def _token_key(token: str) -> str:
    clean = (token or "").strip()
    if not clean:
        return "anonymous"
    return hashlib.sha256(clean.encode("utf-8")).hexdigest()[:12]


def normalize_route(method: str, url: str) -> str:
    """Group Discord endpoints by HTTP method, major resource, and normalized path."""
    parsed = urllib.parse.urlparse(url)
    path = parsed.path or "/"
    parts = [p for p in path.split("/") if p]
    out: list[str] = []
    i = 0
    while i < len(parts):
        seg = parts[i]
        out.append(seg)
        if seg in ("guilds", "channels", "webhooks") and i + 1 < len(parts):
            out.append(parts[i + 1])
            i += 2
            continue
        if seg == "streams" and i + 1 < len(parts):
            out.append(":stream_key")
            i += 2
            continue
        i += 1
    normalized = "/" + "/".join(out)
    normalized = _SNOWFLAKE_RE.sub("/:id", normalized)
    return f"{method.upper()} {parsed.netloc}{normalized}"


@dataclass
class _BucketState:
    bucket_id: str = ""
    remaining: int | None = None
    limit: int | None = None
    reset_at: float = 0.0
    next_allowed_at: float = 0.0


@dataclass
class _TokenBudget:
    lock: threading.Lock = field(default_factory=threading.Lock)
    recent_timestamps: list[float] = field(default_factory=list)
    global_pause_until: float = 0.0
    last_request_at: float = 0.0
    buckets: dict[str, _BucketState] = field(default_factory=dict)
    route_to_bucket: dict[str, str] = field(default_factory=dict)
    total_requests: int = 0
    total_waits: int = 0
    total_429s: int = 0
    total_retries: int = 0


class TokenRateLimiter:
    """Thread-safe per-token sliding-window + Discord bucket rate limit protector."""

    def __init__(
        self,
        max_per_window: int = 18,
        window_seconds: float = 10.0,
        min_spacing_seconds: float = 0.14,
    ) -> None:
        self.max_per_window = max(1, int(max_per_window))
        self.window_seconds = max(1.0, float(window_seconds))
        self.min_spacing_seconds = max(0.0, float(min_spacing_seconds))
        self._guard = threading.Lock()
        self._tokens: dict[str, _TokenBudget] = {}
        self._logger: Callable[[str, str, str], None] | None = None

    def set_logger(self, fn: Callable[[str, str, str], None] | None) -> None:
        self._logger = fn

    def _log(self, level: str, target: str, msg: str) -> None:
        if self._logger:
            try:
                self._logger(level, target, msg)
            except Exception:
                pass

    def _budget_for(self, tkey: str) -> _TokenBudget:
        with self._guard:
            b = self._tokens.get(tkey)
            if b is None:
                b = _TokenBudget()
                self._tokens[tkey] = b
            return b

    def _acquire_slot(self, token: str, route_key: str) -> float:
        """Compute wait time and reserve a request slot for (token, route_key)."""
        tkey = _token_key(token)
        budget = self._budget_for(tkey)
        waited_total = 0.0

        while True:
            wait_sec = 0.0
            now = time.monotonic()
            with budget.lock:
                cutoff = now - self.window_seconds
                budget.recent_timestamps = [t for t in budget.recent_timestamps if t > cutoff]

                if budget.global_pause_until > now:
                    wait_sec = max(wait_sec, budget.global_pause_until - now)

                b_id = budget.route_to_bucket.get(route_key) or route_key
                bstate = budget.buckets.get(b_id)
                if bstate:
                    if bstate.next_allowed_at > now:
                        wait_sec = max(wait_sec, bstate.next_allowed_at - now)
                    if bstate.remaining is not None and bstate.remaining <= 0 and bstate.reset_at > now:
                        wait_sec = max(wait_sec, bstate.reset_at - now)

                if self.min_spacing_seconds > 0 and budget.last_request_at > 0:
                    gap = (budget.last_request_at + self.min_spacing_seconds) - now
                    if gap > 0:
                        wait_sec = max(wait_sec, gap)

                if len(budget.recent_timestamps) >= self.max_per_window:
                    oldest = budget.recent_timestamps[0]
                    win_wait = (oldest + self.window_seconds + 0.05) - now
                    if win_wait > 0:
                        wait_sec = max(wait_sec, win_wait)

                if wait_sec <= 0.005:
                    budget.recent_timestamps.append(now)
                    budget.last_request_at = now
                    budget.total_requests += 1
                    if bstate and bstate.remaining is not None and bstate.remaining > 0:
                        bstate.remaining -= 1
                    return waited_total

                budget.total_waits += 1

            sleep_for = min(wait_sec, 65.0)
            if sleep_for >= 1.5:
                self._log("warn", "ratelimit", f"[{tkey[:6]}] pacing {route_key.split()[0]} wait {sleep_for:.1f}s")
            time.sleep(sleep_for)
            waited_total += sleep_for

    def _update_from_headers(self, token: str, route_key: str, status: int, headers: dict[str, str], body_bytes: bytes) -> tuple[bool, float]:
        """Record Discord rate limit headers and return (should_retry, retry_after_sec)."""
        tkey = _token_key(token)
        budget = self._budget_for(tkey)
        now = time.monotonic()
        low = {str(k).lower(): str(v) for k, v in (headers or {}).items()}

        bucket_hdr = low.get("x-ratelimit-bucket", "").strip()
        rem_hdr = low.get("x-ratelimit-remaining", "").strip()
        lim_hdr = low.get("x-ratelimit-limit", "").strip()
        reset_after_hdr = low.get("x-ratelimit-reset-after", "").strip()
        retry_after_hdr = low.get("retry-after", "").strip()
        is_global_hdr = low.get("x-ratelimit-global", "").strip().lower() == "true"

        retry_after = 0.0
        body_global = False
        if status == 429:
            try:
                parsed = json.loads(body_bytes.decode("utf-8", errors="ignore") or "{}")
                if isinstance(parsed, dict):
                    if parsed.get("retry_after") is not None:
                        retry_after = float(parsed["retry_after"])
                    if parsed.get("global"):
                        body_global = True
            except Exception:
                pass
            if retry_after <= 0 and retry_after_hdr:
                try:
                    retry_after = float(retry_after_hdr)
                except ValueError:
                    retry_after = 0.0
            if retry_after <= 0:
                try:
                    retry_after = float(reset_after_hdr or 5.0)
                except ValueError:
                    retry_after = 5.0
            retry_after = min(max(retry_after, 0.5), 60.0) + random.uniform(0.15, 0.45)

        with budget.lock:
            b_id = bucket_hdr or budget.route_to_bucket.get(route_key) or route_key
            if bucket_hdr:
                budget.route_to_bucket[route_key] = bucket_hdr
            bstate = budget.buckets.get(b_id)
            if bstate is None:
                bstate = _BucketState(bucket_id=b_id)
                budget.buckets[b_id] = bstate

            if lim_hdr:
                try:
                    bstate.limit = int(float(lim_hdr))
                except ValueError:
                    pass
            if rem_hdr:
                try:
                    bstate.remaining = int(float(rem_hdr))
                except ValueError:
                    pass
            if reset_after_hdr:
                try:
                    ra = float(reset_after_hdr)
                    bstate.reset_at = now + max(0.05, ra) + 0.08
                except ValueError:
                    pass

            if status == 429:
                budget.total_429s += 1
                if is_global_hdr or body_global or not bucket_hdr:
                    budget.global_pause_until = max(budget.global_pause_until, now + retry_after)
                else:
                    bstate.remaining = 0
                    bstate.next_allowed_at = max(bstate.next_allowed_at, now + retry_after)
                    bstate.reset_at = max(bstate.reset_at, now + retry_after)

        if status == 429:
            scope = "GLOBAL" if (is_global_hdr or body_global) else "route"
            self._log("warn", "ratelimit", f"[{tkey[:6]}] HTTP 429 ({scope}) on {route_key} — backing off {retry_after:.1f}s")
            return True, retry_after
        return False, 0.0

    def request_bytes(
        self,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        token: str = "",
        timeout: float = 15.0,
        max_retries: int = 3,
        route_hint: str = "",
    ) -> tuple[int, bytes, dict[str, str]]:
        """Execute an HTTP request guarded by per-token & per-route Discord rate limits."""
        hdrs = dict(headers or {})
        eff_token = token or hdrs.get("authorization") or hdrs.get("Authorization") or ""
        route_key = route_hint or normalize_route(method, url)
        tkey = _token_key(eff_token)
        attempts = max(1, int(max_retries))

        for attempt in range(attempts):
            last_attempt = attempt >= attempts - 1
            self._acquire_slot(eff_token, route_key)
            req = urllib.request.Request(url, data=data, method=method.upper(), headers=hdrs)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
                    resp_hdrs = {k: v for k, v in resp.headers.items()}
                    self._update_from_headers(eff_token, route_key, resp.status, resp_hdrs, raw)
                    return int(resp.status), raw, resp_hdrs
            except urllib.error.HTTPError as exc:
                try:
                    raw = exc.read()
                except Exception:
                    raw = b""
                resp_hdrs = {k: v for k, v in (exc.headers.items() if exc.headers else [])}
                should_retry, retry_after = self._update_from_headers(eff_token, route_key, exc.code, resp_hdrs, raw)
                if should_retry and not last_attempt:
                    with self._budget_for(tkey).lock:
                        self._budget_for(tkey).total_retries += 1
                    time.sleep(retry_after)
                    continue
                if exc.code >= 500 and not last_attempt:
                    with self._budget_for(tkey).lock:
                        self._budget_for(tkey).total_retries += 1
                    time.sleep(min(12.0, 1.5 * (attempt + 1)))
                    continue
                return int(exc.code), raw, resp_hdrs
            except Exception as exc:
                if not last_attempt:
                    with self._budget_for(tkey).lock:
                        self._budget_for(tkey).total_retries += 1
                    time.sleep(min(8.0, 1.5 * (attempt + 1)))
                    continue
                msg = json.dumps({"message": str(exc)}).encode("utf-8")
                return 0, msg, {}
        return 0, b"{}", {}

    def request_json(
        self,
        url: str,
        method: str = "GET",
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
        token: str = "",
        timeout: float = 15.0,
        max_retries: int = 3,
        route_hint: str = "",
    ) -> tuple[int, Any, dict[str, str]]:
        """Execute a rate-limited request and decode JSON response safely."""
        status, raw, resp_hdrs = self.request_bytes(
            url=url,
            method=method,
            headers=headers,
            data=data,
            token=token,
            timeout=timeout,
            max_retries=max_retries,
            route_hint=route_hint,
        )
        if not raw:
            return status, {}, resp_hdrs
        try:
            return status, json.loads(raw.decode("utf-8")), resp_hdrs
        except Exception:
            return status, {"message": raw.decode("utf-8", errors="ignore")}, resp_hdrs

    def stats_snapshot(self) -> dict[str, Any]:
        """Return safe per-token telemetry without exposing token secrets."""
        now = time.monotonic()
        with self._guard:
            items = list(self._tokens.items())
        tokens_summary: list[dict[str, Any]] = []
        total_req = 0
        total_waits = 0
        total_429 = 0
        any_paused = False
        max_pause = 0.0
        for tkey, budget in items:
            with budget.lock:
                cutoff = now - self.window_seconds
                active_in_window = len([t for t in budget.recent_timestamps if t > cutoff])
                pause_rem = max(0.0, budget.global_pause_until - now)
                total_req += budget.total_requests
                total_waits += budget.total_waits
                total_429 += budget.total_429s
                if pause_rem > 0:
                    any_paused = True
                    max_pause = max(max_pause, pause_rem)
                tokens_summary.append({
                    "token_hash": tkey,
                    "requests": budget.total_requests,
                    "waits": budget.total_waits,
                    "rate_limited_429": budget.total_429s,
                    "retries": budget.total_retries,
                    "window_used": active_in_window,
                    "window_cap": self.max_per_window,
                    "pause_remaining_sec": round(pause_rem, 1),
                    "tracked_buckets": len(budget.buckets),
                })
        return {
            "window_seconds": self.window_seconds,
            "max_per_window": self.max_per_window,
            "min_spacing_seconds": self.min_spacing_seconds,
            "total_requests": total_req,
            "total_waits": total_waits,
            "total_429s": total_429,
            "global_paused": any_paused,
            "pause_remaining_sec": round(max_pause, 1),
            "tokens": tokens_summary,
        }


RATE_LIMITER = TokenRateLimiter()
