"""Threaded HTTP + SSE server for Discord Badge Studio desktop web UI."""
from __future__ import annotations

import json
import mimetypes
import queue
import sys
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from backend.engines import (
    BadgeStudioController,
    EventBus,
    CredentialsStore,
    GamesController,
    HypeSquadController,
    OrbVoidController,
    ProfileController,
    QuestsController,
    StreamController,
)
from backend.error_handler import ERROR_HANDLER, is_benign_disconnect
from backend.rate_limiter import RATE_LIMITER

ROOT_DIR = Path(__file__).resolve().parent.parent
APP_DIR = ROOT_DIR / "app"
ASSETS_DIR = ROOT_DIR / "assets"

mimetypes.add_type("image/svg+xml", ".svg")
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")


class AppContext:
    """Shared service container bound onto HTTPServer."""

    def __init__(self) -> None:
        self.bus = EventBus()
        self.creds = CredentialsStore(self.bus)
        self.bus.set_secrets_provider(self.creds.all_secrets)
        ERROR_HANDLER.install_hooks(self.bus)
        RATE_LIMITER.set_logger(
            lambda lvl, tgt, msg: self.bus.emit_log("ratelimit" if lvl == "warn" else "system", lvl, tgt, msg)
        )
        self.games = GamesController(self.bus, self.creds)
        self.stream = StreamController(self.bus, self.creds)
        self.profile = ProfileController(self.bus, self.creds)
        self.badge_studio = BadgeStudioController(self.bus, self.creds)
        self.hypesquad = HypeSquadController(self.bus, self.creds, self.badge_studio)
        self.orb_void = OrbVoidController(self.bus, self.creds, self.badge_studio)
        self.quests = QuestsController(self.bus, self.creds, self.games, self.orb_void)
        self.creds.add_on_change(
            lambda tc, _cc: (
                self.stream.invalidate_caches(clear_guilds=tc),
                self.badge_studio.invalidate_cache() if tc else None,
                self.orb_void.invalidate_cache(clear_history=tc) if tc else None,
                self.quests.invalidate_cache() if tc else None,
            )
        )
        self.started_at = time.time()
        self.bus.emit_log("system", "ok", "studio", "Discord Badge Studio backend initialized.")


class StudioHandler(BaseHTTPRequestHandler):
    server_version = "DiscordBadgeStudio/2.0"

    def log_message(self, format: str, *args: Any) -> None:
        return

    @property
    def ctx(self) -> AppContext:
        return self.server.ctx  # type: ignore[attr-defined]

    def _send_json(self, payload: Any, status: int = 200) -> None:
        try:
            body = json.dumps(payload, default=str).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except Exception as exc:
            if not is_benign_disconnect(exc):
                ERROR_HANDLER.capture("system", "http send_json", exc, emit=False)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _serve_file(self, base_dir: Path, rel_path: str) -> None:
        clean = urllib.parse.unquote(rel_path).lstrip("/")
        target = (base_dir / clean).resolve()
        try:
            target.relative_to(base_dir.resolve())
        except ValueError:
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        ctype, _ = mimetypes.guess_type(str(target))
        if target.suffix.lower() == ".svg":
            ctype = "image/svg+xml"
        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        if base_dir == ASSETS_DIR:
            self.send_header("Cache-Control", "public, max-age=3600")
        else:
            self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            self.wfile.write(data)
        except Exception as exc:
            if not is_benign_disconnect(exc):
                ERROR_HANDLER.capture("system", "http serve_file", exc, emit=False)

    def _serve_sse(self) -> None:
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        sub = self.ctx.bus.subscribe()
        try:
            init_payload = json.dumps({
                "games": self.ctx.games.status_snapshot(),
                "stream": self.ctx.stream.status_snapshot(),
            }, default=str)
            self.wfile.write(f"event: init\ndata: {init_payload}\n\n".encode("utf-8"))
            self.wfile.flush()

            while True:
                try:
                    msg = sub.get(timeout=15.0)
                    ev_name = msg.get("event", "message")
                    ev_data = json.dumps(msg.get("data", {}), default=str)
                    self.wfile.write(f"event: {ev_name}\ndata: {ev_data}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except Exception:
            pass
        finally:
            self.ctx.bus.unsubscribe(sub)

    def _overview_payload(self, force_live: bool = False) -> dict[str, Any]:
        if force_live:
            self.ctx.creds.get_live_badges(force=True)
        sess = self.ctx.creds.read_session()
        prefs = self.ctx.creds.read_prefs()
        return {
            "ok": True,
            "uptime_sec": int(time.time() - self.ctx.started_at),
            "auth_summary": {
                "has_token": bool((sess.get("token") or "").strip()),
                "has_cookie": bool((sess.get("cookie") or "").strip()),
                "has_clearance": "cf_clearance=" in (sess.get("cookie") or ""),
                "has_viewer_token": bool((sess.get("viewer_token") or "").strip()),
                "has_analytics": bool((sess.get("analytics_token") or "").strip()),
                "has_fingerprint": bool((sess.get("fingerprint") or "").strip()),
            },
            "games": self.ctx.games.status_snapshot(),
            "stream": self.ctx.stream.status_snapshot(),
            "prefs": prefs,
            "logs": self.ctx.bus.recent_logs(200),
        }

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        try:
            self._handle_get(path, qs)
        except Exception as exc:
            if is_benign_disconnect(exc):
                return
            status, payload = ERROR_HANDLER.handle_http_exception("GET", path, exc)
            self._send_json(payload, status)

    def _handle_get(self, path: str, qs: dict[str, list[str]]) -> None:

        if path == "/" or path == "/index.html":
            self._serve_file(APP_DIR, "index.html")
            return
        if path.startswith("/app/"):
            self._serve_file(APP_DIR, path[len("/app/"):])
            return
        if path.startswith("/assets/"):
            self._serve_file(ASSETS_DIR, path[len("/assets/"):])
            return
        if path == "/api/events":
            self._serve_sse()
            return
        if path == "/api/overview":
            force_live = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self._overview_payload(force_live=force_live))
            return
        if path == "/api/games/catalog":
            q = (qs.get("q") or [""])[0]
            limit = int((qs.get("limit") or ["60"])[0])
            self._send_json({"ok": True, "titles": self.ctx.games.search_catalog(q, limit)})
            return
        if path == "/api/games/schedule":
            self._send_json({"ok": True, "schedule": self.ctx.games.get_schedule_info()})
            return
        if path == "/api/stream/guilds":
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.stream.fetch_guilds(force=force))
            return
        if path == "/api/stream/channels":
            gid = (qs.get("guild_id") or [""])[0]
            force = (qs.get("force") or ["0"])[0] == "1"
            if not gid:
                self._send_json({"ok": False, "error": "guild_id is required"}, 400)
                return
            self._send_json(self.ctx.stream.fetch_voice_channels(gid, force=force))
            return
        if path == "/api/stream/explorer/refresh":
            gid = (qs.get("guild_id") or [""])[0]
            cid = (qs.get("channel_id") or [""])[0]
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.stream.refresh_explorer(guild_id=gid, channel_id=cid, force=force))
            return
        if path == "/api/rate-limit":
            self._send_json({"ok": True, "rate_limiter": RATE_LIMITER.stats_snapshot()})
            return
        if path == "/api/health/errors":
            self._send_json({"ok": True, "errors": ERROR_HANDLER.snapshot(), "rate_limiter": RATE_LIMITER.stats_snapshot()})
            return
        if path == "/api/profile":
            uid = (qs.get("user_id") or [""])[0]
            self._send_json(self.ctx.profile.inspect(uid))
            return
        if path == "/api/badge-studio":
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.badge_studio.get_studio_payload(force=force))
            return
        if path == "/api/hypesquad/status":
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.hypesquad.get_status(force=force))
            return
        if path == "/api/orb-void/status":
            force = (qs.get("force") or ["0"])[0] == "1"
            scope = (qs.get("scope") or ["all"])[0].strip().lower()
            if scope not in ("all", "balance", "badge"):
                scope = "all"
            self._send_json(self.ctx.orb_void.get_status(force=force, scope=scope))
            return
        if path == "/api/quests":
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.quests.get_quests(force=force))
            return
        if path == "/api/auth/accounts":
            force = (qs.get("force") or ["0"])[0] == "1"
            self._send_json(self.ctx.creds.get_auth_accounts(force=force))
            return
        if path == "/api/settings":
            sess = self.ctx.creds.read_session()
            prefs = self.ctx.creds.read_prefs()
            self._send_json({"ok": True, "session": sess, "prefs": prefs})
            return
        if path == "/api/settings/discord-consent":
            self._send_json(self.ctx.creds.get_discord_privacy_consent())
            return
        if path == "/captcha-widget":
            sitekey = (qs.get("sitekey") or [""])[0]
            rqdata = (qs.get("rqdata") or [""])[0]
            html = (
                "<!doctype html><html><head><meta charset='utf-8'><title>Discord Captcha Verification</title>"
                "<style>body{margin:0;min-height:100vh;display:grid;place-items:center;"
                "background:#0a0f0d;color:#e5ece8;font-family:system-ui,Segoe UI,sans-serif;}"
                ".box{padding:26px 28px;border-radius:16px;background:#111916;"
                "border:1px solid rgba(52,211,153,.28);text-align:center;box-shadow:0 20px 50px rgba(0,0,0,.55);}"
                "h2{margin:0 0 6px;font-size:16px;color:#f8fafc;}p{margin:0 0 16px;font-size:12.5px;color:#9cb5a8;}"
                "#c{display:flex;justify-content:center;min-height:78px;}</style></head><body>"
                "<div class='box'><h2>Complete Discord Verification</h2>"
                "<p id='m'>Complete the captcha below to finish signing in.</p><div id='c'></div></div>"
                "<script>"
                f"var KEY={json.dumps(sitekey)};var DATA={json.dumps(rqdata)};"
                "function ready(){var id=hcaptcha.render('c',{sitekey:KEY,theme:'dark',callback:function(t){"
                "document.getElementById('m').textContent='Verified! Returning to Discord Badge Studio...';"
                "if(window.opener){window.opener.postMessage({type:'dbs_hcaptcha_done',token:t},window.location.origin);}"
                "setTimeout(function(){window.close();},450);}});"
                "if(DATA){try{hcaptcha.setData(id,{rqdata:DATA});}catch(e){}}}"
                "</script>"
                "<script src='https://js.hcaptcha.com/1/api.js?render=explicit&onload=ready' async defer></script>"
                "</body></html>"
            ).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(html)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        body = self._read_json()
        try:
            self._handle_post(path, body)
        except Exception as exc:
            if is_benign_disconnect(exc):
                return
            status, payload = ERROR_HANDLER.handle_http_exception("POST", path, exc)
            self._send_json(payload, status)

    def _handle_post(self, path: str, body: dict[str, Any]) -> None:

        if path == "/api/games/daily/start":
            res = self.ctx.games.start_daily_endpoint(
                hours_per_title=float(body.get("hours_per_title") or 0.5),
                title_count=int(body.get("title_count") or 0),
            )
            self._send_json(res)
            return
        if path == "/api/games/variety/start":
            res = self.ctx.games.start_variety_claim(
                count=int(body.get("count") or 25),
                shuffle=bool(body.get("shuffle")),
                hours_per_game=float(body.get("hours_per_game") or 1.0),
            )
            self._send_json(res)
            return
        if path == "/api/games/standins/start":
            tids = body.get("title_ids") or []
            res = self.ctx.games.start_standins(
                title_ids=[str(x) for x in tids],
                hours=float(body.get("hours") or 1.0),
            )
            self._send_json(res)
            return
        if path == "/api/games/stop":
            self._send_json(self.ctx.games.stop())
            return
        if path == "/api/games/schedule/install":
            self._send_json(self.ctx.games.install_schedule(str(body.get("time") or "09:00")))
            return
        if path == "/api/games/schedule/remove":
            self._send_json(self.ctx.games.remove_schedule())
            return
        if path == "/api/games/fingerprint":
            from backend import games as _g
            raw_in = str(body.get("value") or "").strip().strip('"')
            exe_path = str(body.get("exe_path") or "").strip().strip('"')
            sess = self.ctx.creds.read_session()
            aid = _g.extract_account_snowflake(sess.get("token", "")) or "0"
            if not raw_in:
                target_exe = exe_path if (exe_path and Path(exe_path).is_file()) else ""
                if not target_exe:
                    for cand in (r"C:\Windows\explorer.exe", r"C:\Windows\System32\notepad.exe", sys.executable):
                        if cand and Path(cand).is_file():
                            target_exe = cand
                            break
                val = _g.build_binary_signature(aid, file_path=target_exe)
            elif raw_in.isdigit() and len(raw_in) <= 8:
                val = _g.build_binary_signature(aid, active_pid=int(raw_in))
            elif Path(raw_in).is_file():
                val = _g.build_binary_signature(aid, file_path=raw_in)
            elif ":" in raw_in or raw_in.lower().endswith(".exe"):
                self._send_json({"ok": False, "error": f"Executable file not found: {raw_in}"}, 400)
                return
            else:
                val = raw_in
            self.ctx.creds.write_session({"fingerprint": val})
            self.ctx.bus.emit_log("games", "ok", "fingerprint", f"Executable fingerprint saved ({val[:16]}...)")
            self._send_json({"ok": True, "fingerprint": val})
            return

        if path == "/api/stream/consent/check":
            self._send_json(self.ctx.stream.check_consent_and_badge())
            return
        if path == "/api/stream/consent/grant":
            self._send_json(self.ctx.stream.grant_consent())
            return
        if path == "/api/stream/start":
            res = self.ctx.stream.start(
                guild_id=str(body.get("guild_id") or ""),
                channel_id=str(body.get("channel_id") or ""),
                guild_name=str(body.get("guild_name") or ""),
            )
            self._send_json(res)
            return
        if path == "/api/stream/stop":
            self._send_json(self.ctx.stream.stop())
            return
        if path == "/api/stream/rejoin":
            self._send_json(self.ctx.stream.force_rejoin())
            return

        if path == "/api/logs/clear":
            self.ctx.bus.clear_logs()
            self._send_json({"ok": True})
            return

        if path == "/api/settings/session/save":
            updates = body.get("updates")
            if isinstance(updates, dict):
                saved = self.ctx.creds.write_session(updates)
                self._send_json({"ok": True, "session": saved})
                return
            field = str(body.get("field") or "")
            value = body.get("value")
            if field in self.ctx.creds.SESSION_DEFAULTS:
                saved = self.ctx.creds.write_session({field: value})
                self.ctx.bus.emit_log("settings", "ok", "session.json", f"Saved {field}")
                self._send_json({"ok": True, "session": saved})
                return
            self._send_json({"ok": False, "error": "Invalid session field"}, 400)
            return

        if path == "/api/settings/session/reset":
            field = str(body.get("field") or "")
            saved = self.ctx.creds.reset_session_field(field)
            self._send_json({"ok": True, "session": saved})
            return

        if path == "/api/settings/session/reset-all":
            if body.get("confirm") is not True:
                self._send_json({"ok": False, "error": "Confirmation required"}, 400)
                return
            self.ctx.games.stop()
            self.ctx.stream.stop()
            blank = self.ctx.creds.reset_all_session()
            self._send_json({"ok": True, "session": blank})
            return

        if path == "/api/settings/env/save":
            key = str(body.get("key") or "").strip()
            value = str(body.get("value") or "").strip()
            if key not in ("BOT_TOKEN", "USER_ID", "USER_TOKEN"):
                self._send_json({"ok": False, "error": "Unsupported .env key"}, 400)
                return
            env = self.ctx.creds.write_env_key(key, value)
            self._send_json({"ok": True, "env": env})
            return

        if path == "/api/settings/prefs/save":
            updates = body.get("updates") or {}
            prefs = self.ctx.creds.write_prefs(updates if isinstance(updates, dict) else {})
            self._send_json({"ok": True, "prefs": prefs})
            return

        if path == "/api/settings/validate-token":
            tok = str(body.get("token") or "")
            field = str(body.get("field") or "")
            self._send_json(self.ctx.creds.validate_token(tok, field=field))
            return

        if path == "/api/settings/refresh-analytics":
            self._send_json(self.ctx.creds.refresh_analytics())
            return

        if path == "/api/settings/fetch-cookies":
            self._send_json(self.ctx.creds.auto_fetch_cookies())
            return
        if path == "/api/settings/discord-consent":
            us = body.get("usage_statistics")
            ps = body.get("personalization")
            self._send_json(
                self.ctx.creds.set_discord_privacy_consent(
                    usage_statistics=(bool(us) if us is not None else None),
                    personalization=(bool(ps) if ps is not None else None),
                )
            )
            return
        if path == "/api/settings/discord-login":
            self._send_json(
                self.ctx.creds.login_with_credentials(
                    email=str(body.get("email") or ""),
                    password=str(body.get("password") or ""),
                    field=str(body.get("field") or "token"),
                    captcha_key=str(body.get("captcha_key") or ""),
                    captcha_rqtoken=str(body.get("captcha_rqtoken") or ""),
                    fingerprint=str(body.get("fingerprint") or ""),
                )
            )
            return
        if path == "/api/settings/discord-login/mfa":
            self._send_json(
                self.ctx.creds.submit_mfa_totp(
                    code=str(body.get("code") or ""),
                    ticket=str(body.get("ticket") or ""),
                    field=str(body.get("field") or "token"),
                    fingerprint=str(body.get("fingerprint") or ""),
                )
            )
            return

        if path == "/api/hypesquad/join":
            self._send_json(self.ctx.hypesquad.join_house(int(body.get("house_id") or 0)))
            return
        if path == "/api/hypesquad/leave":
            self._send_json(self.ctx.hypesquad.leave_house())
            return
        if path == "/api/orb-void/throw":
            self._send_json(
                self.ctx.orb_void.throw_orbs(
                    quantity=body.get("quantity") or 0,
                    confirm=(body.get("confirm") is True),
                )
            )
            return
        if path == "/api/quests/enroll":
            self._send_json(
                self.ctx.quests.enroll_quest(
                    quest_id=str(body.get("quest_id") or ""),
                    captcha_key=str(body.get("captcha_key") or ""),
                    captcha_rqtoken=str(body.get("captcha_rqtoken") or ""),
                )
            )
            return
        if path == "/api/quests/start":
            self._send_json(
                self.ctx.quests.start_quest(
                    quest_id=str(body.get("quest_id") or ""),
                    channel_id=str(body.get("channel_id") or ""),
                )
            )
            return
        if path == "/api/quests/stop":
            self._send_json(self.ctx.quests.stop_active())
            return
        if path == "/api/quests/claim":
            self._send_json(
                self.ctx.quests.claim_reward(
                    quest_id=str(body.get("quest_id") or ""),
                    captcha_key=str(body.get("captcha_key") or ""),
                    captcha_rqtoken=str(body.get("captcha_rqtoken") or ""),
                )
            )
            return
        if path == "/api/auth/logout":
            slot = str(body.get("slot") or "main").strip().lower()
            if slot == "alt":
                self.ctx.creds.reset_session_field("viewer_token")
                self.ctx.bus.emit_log("settings", "info", "auth", "Logged out Alt Viewer account.")
            else:
                self.ctx.games.stop()
                self.ctx.stream.stop()
                self.ctx.quests.stop_active()
                self.ctx.creds.reset_session_field("token")
                self.ctx.bus.emit_log("settings", "info", "auth", "Logged out Main Discord account.")
            self.ctx.creds._accounts_cache = None
            self._send_json(self.ctx.creds.get_auth_accounts(force=True))
            return
        if path == "/api/auth/join-support":
            self._send_json(
                self.ctx.creds.join_support_server(
                    field=str(body.get("field") or "token"),
                    captcha_key=str(body.get("captcha_key") or ""),
                    captcha_rqtoken=str(body.get("captcha_rqtoken") or ""),
                    opt_in=(body.get("opt_in") is True),
                )
            )
            return

        if path == "/api/open-url":
            target_url = str(body.get("url") or "").strip()
            allowed = {
                "https://discord.gg/rRsZZNzaqh",
                "https://github.com/sonuworks/discord-badge-maximizer",
            }
            if target_url not in allowed:
                self._send_json({"ok": False, "error": "Unsupported external URL"}, 400)
                return
            webbrowser.open(target_url)
            self._send_json({"ok": True})
            return

        self.send_error(HTTPStatus.NOT_FOUND)


def create_server(host: str = "127.0.0.1", port: int = 0) -> tuple[ThreadingHTTPServer, int]:
    """Create and bind the threaded HTTP/SSE server."""
    server = ThreadingHTTPServer((host, port), StudioHandler)
    server.daemon_threads = True
    server.ctx = AppContext()  # type: ignore[attr-defined]
    bound_port = server.server_address[1]
    return server, bound_port
