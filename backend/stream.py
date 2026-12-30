#!/usr/bin/env python3
"""
Discord Stream Time Engine

Headless Gateway + Voice + Video Streamer + Go Live streamer that accumulates
real streaming hours for the Discord Streaming Badge.

Unlike game badges (tracked via client-side /science telemetry),
the streaming badge requires an ACTIVE gateway voice session with
a registered Go Live stream. This script:

1. Connects to Discord's main Gateway WebSocket
2. Joins a voice channel (Opcode 4 Voice State Update)
3. Completes the Voice WebSocket + UDP handshake
4. Initiates Go Live (Opcode 18 Stream Create)
5. Connects to the stream's dedicated Voice WebSocket
6. Streams real H.264 video and Opus audio from local media (or fallback silent Opus audio)
7. Handles DAVE E2EE (MLS protocol) and periodic RTCP Sender Reports
8. Manages heartbeats across all 3 WebSocket connections

Requirements:
- Python 3.10+
- pip install -r requirements.txt (cryptography>=41.0.0, dave.py>=1.1.0)
- FFmpeg on system PATH (required for real video streaming; silent audio fallback used if missing)
"""
from __future__ import annotations

import base64
import json
import os
import random
import re
import select
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAS_CRYPTO = True
except ImportError:
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "cryptography"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        HAS_CRYPTO = True
    except Exception:
        HAS_CRYPTO = False

try:
    import dave
    HAS_DAVE = True
except ImportError:
    try:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "dave.py"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        import dave
        HAS_DAVE = True
    except Exception:
        HAS_DAVE = False

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
STATE_FILE = ROOT / "session.json"

from backend.rate_limiter import RATE_LIMITER

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ME_URL = "https://discord.com/api/v9/users/@me?with_analytics_token=true"
USERS_URL = "https://discord.com/api/v9/users"
SCIENCE_URL = "https://discord.com/api/v9/science"
CONSENT_URL = "https://discord.com/api/v9/users/@me/consent"
BADGES_URL = "https://discord.com/api/v9/users/@me/badges"
STREAMS_URL = "https://discord.com/api/v9/streams"
PROPERTIES_URL = "https://cordapi.dolfi.es/api/v2/properties/windows"
GATEWAY_URL = "gateway.discord.gg"

VOICE_BACKEND = "0.22.4"
STREAM_BACKEND = "0.22.4+shauno.link.protocol.awareness-e5c426be5"
RTC_WORKER = "1.7.10"
MAX_CYCLE_SECONDS = 10 * 3600
LEVEL_BADGE_IDS = (20, 21, 19, 18)
STREAMING_BADGE_ID = 19

CLIENT_VERSION = "1.0.9253"
CLIENT_BUILD_NUMBER = 594031
NATIVE_BUILD_NUMBER = 88414
OS_VERSION = "10.0.26200"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) discord/1.0.9253 Chrome/148.0.7778.280 "
    "Electron/42.7.1 Safari/537.36"
)

AUTH_MAX_AGE = 12 * 3600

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

OPUS_SILENCE = b"\xf8\xff\xfe"


def _user_id_from_token(token: str) -> str:
    try:
        first = token.split(".", 1)[0]
        pad = "=" * (-len(first) % 4)
        return base64.b64decode(first + pad).decode("utf-8")
    except Exception:
        return ""


class Console:
    RED = "\x1b[91m"
    ORANGE = "\x1b[38;5;208m"
    GREEN = "\x1b[92m"
    YELLOW = "\x1b[93m"
    CYAN = "\x1b[96m"
    WHITE = "\x1b[97m"
    GREY = "\x1b[90m"
    MAGENTA = "\x1b[95m"
    RESET = "\x1b[0m"

    def __init__(self) -> None:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        if sys.platform == "win32":
            self._enable_ansi()

    @staticmethod
    def _enable_ansi() -> None:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)

    @staticmethod
    def get_terminal_size() -> int:
        try:
            columns, _ = shutil.get_terminal_size()
            return columns
        except Exception:
            return 80

    def create_border(self, char: str = "═") -> str:
        width = self.get_terminal_size()
        return char * max(10, width - 2)

    def _stamp(self) -> str:
        return f"{self.GREY}{time.strftime('%H:%M:%S')}{self.RESET}"

    def _line(self, glyph: str, target: str, detail: str, color: str) -> None:
        print(f"  {self._stamp()} {glyph} {self.WHITE}{target}{self.RESET} {self.GREY}·{self.RESET} {color}{detail}{self.RESET}")

    def ok(self, target: str, detail: str) -> None:
        self._line(f"{self.GREEN}✓{self.RESET}", target, detail, self.GREEN)

    def sent(self, target: str, detail: str) -> None:
        self._line(f"{self.CYAN}↑{self.RESET}", target, detail, self.CYAN)

    def live(self, target: str, detail: str) -> None:
        self._line(f"{self.MAGENTA}●{self.RESET}", target, detail, self.MAGENTA)

    def warn(self, target: str, detail: str) -> None:
        self._line(f"{self.YELLOW}!{self.RESET}", target, detail, self.YELLOW)

    def err(self, target: str, detail: str) -> None:
        self._line(f"{self.RED}✗{self.RESET}", target, detail, self.RED)

    def info(self, target_or_detail: str, detail: str = "") -> None:
        if detail:
            self._line(f"{self.CYAN}ℹ{self.RESET}", target_or_detail, detail, self.WHITE)
        else:
            print(f"  {self._stamp()} {self.GREY}·{self.RESET} {self.WHITE}{target_or_detail}{self.RESET}")

    def rule(self, char: str = "─", color: str | None = None) -> None:
        width = self.get_terminal_size()
        c = color if color is not None else self.CYAN
        print(f"{c}{char * width}{self.RESET}")

    def print_separator(self, char: str = "─") -> None:
        self.rule(char, self.CYAN)

    def clear(self) -> None:
        print("\x1b[2J\x1b[3J\x1b[H", end="")

    def banner(self) -> None:
        self.clear()
        width = self.get_terminal_size()
        border = self.create_border("═")
        title = "DISCORD STREAM MAXIMIZER"
        subtitle = "Gateway + Voice + Video Streamer + Go Live Streaming Engine"
        pad_t = " " * max(0, (width - len(title) - 2) // 2)
        pad_t_r = " " * max(0, width - len(title) - 2 - len(pad_t))
        pad_s = " " * max(0, (width - len(subtitle) - 2) // 2)
        pad_s_r = " " * max(0, width - len(subtitle) - 2 - len(pad_s))
        print()
        print(f"{self.CYAN}╔{border}╗{self.RESET}")
        print(f"{self.CYAN}║{self.RESET}{pad_t}{self.WHITE}{title}{self.RESET}{pad_t_r}{self.CYAN}║{self.RESET}")
        print(f"{self.CYAN}║{self.RESET}{pad_s}{self.GREY}{subtitle}{self.RESET}{pad_s_r}{self.CYAN}║{self.RESET}")
        print(f"{self.CYAN}╚{border}╝{self.RESET}")
        print()


@dataclass
class State:
    token: str = ""
    cookie: str = ""
    fingerprint: str = ""
    analytics_token: str = ""
    fetched_at: int = 0
    total_stream_hours_claimed: float = 0.0
    total_stream_sessions: int = 0
    last_guild_id: str = ""
    last_channel_id: str = ""
    viewer_token: str = ""

    @classmethod
    def load(cls) -> "State":
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
                known_keys = set(cls().__dict__.keys())
                filtered = {k: v for k, v in data.items() if k in known_keys}
                return cls(**filtered)
            except Exception:
                pass
        return cls()

    def save(self) -> None:
        existing = {}
        if STATE_FILE.exists():
            try:
                existing = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                pass
        existing.update(asdict(self))
        STATE_FILE.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    @property
    def is_stale(self) -> bool:
        return not self.analytics_token or (time.time() - self.fetched_at) > AUTH_MAX_AGE

    @property
    def has_cookie(self) -> bool:
        return bool(self.cookie.strip())

    @property
    def has_token(self) -> bool:
        return bool(self.token.strip())

    @property
    def has_viewer_token(self) -> bool:
        return bool(self.viewer_token.strip())


def _local_props() -> dict:
    return {
        "os": "Windows",
        "browser": "Discord Client",
        "release_channel": "stable",
        "client_version": CLIENT_VERSION,
        "os_version": OS_VERSION,
        "os_arch": "x64",
        "app_arch": "x64",
        "system_locale": "en-US",
        "has_client_mods": False,
        "browser_user_agent": USER_AGENT,
        "browser_version": "42.7.1",
        "os_sdk_version": "26200",
        "client_build_number": CLIENT_BUILD_NUMBER,
        "native_build_number": NATIVE_BUILD_NUMBER,
        "client_event_source": None,
        "client_app_state": "focused",
    }


def build_super_props(launch_signature: str, heartbeat_session: str) -> tuple[str, dict]:
    try:
        req = urllib.request.Request(
            PROPERTIES_URL,
            method="POST",
            data=b"{}",
            headers={"content-type": "application/json", "user-agent": USER_AGENT},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            props = json.loads(resp.read().decode("utf-8"))["properties"]
    except Exception:
        props = _local_props()
    props["client_launch_id"] = str(uuid.uuid4())
    props["launch_signature"] = launch_signature
    props["client_heartbeat_session_id"] = heartbeat_session
    raw = json.dumps(props, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(raw).decode("ascii"), props


def _ua_from_super_props(super_props: str) -> str:
    if super_props:
        try:
            raw = base64.b64decode(super_props).decode("utf-8")
            parsed = json.loads(raw)
            ua = parsed.get("browser_user_agent") if isinstance(parsed, dict) else ""
            if ua:
                return str(ua)
        except Exception:
            pass
    return USER_AGENT


def _read_analytics_token(auth_token: str, super_props: str) -> tuple[str, int]:
    headers = {
        "authorization": auth_token,
        "user-agent": _ua_from_super_props(super_props),
        "x-super-properties": super_props,
    }
    status, data, _ = RATE_LIMITER.request_json(
        ME_URL,
        method="GET",
        headers=headers,
        token=auth_token,
        timeout=15,
    )
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"token rejected (HTTP {status})")
    token = data.get("analytics_token")
    if not token:
        raise RuntimeError("no analytics_token returned by discord")
    return token, int(data.get("premium_type") or 0)


def ensure_token(state: State, super_props: str) -> None:
    if not state.is_stale:
        return
    token, _ = _read_analytics_token(state.token, super_props)
    state.analytics_token = token
    state.fetched_at = int(time.time())
    state.save()


def _fetch_base_cookies(url: str = "https://discord.com/app") -> str:
    req = urllib.request.Request(url, headers={"user-agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as exc:
        raw = exc.headers.get_all("Set-Cookie") or []
    except Exception:
        return ""
    pairs = [c.split(";", 1)[0].strip() for c in raw]
    return "; ".join(p for p in pairs if "=" in p)


def _refresh_cookie_preserving_clearance(state: State) -> bool:
    saved = state.cookie or ""
    fresh = _fetch_base_cookies()
    if not fresh:
        return bool(saved)
    clearance = re.search(r"cf_clearance=[^;\s]+", saved)
    if clearance and "cf_clearance=" not in fresh:
        fresh += "; " + clearance.group(0)
    state.cookie = fresh
    state.save()
    return True


@dataclass(frozen=True)
class Session:
    heartbeat_session: str
    launch_signature: str
    super_props: str
    props_dict: dict

    @classmethod
    def new(cls) -> "Session":
        hb = str(uuid.uuid4())
        sig = str(uuid.uuid4())
        b64_props, raw_props = build_super_props(sig, hb)
        return cls(hb, sig, b64_props, raw_props)


class MiniWebSocket:
    """Pure stdlib websocket client (RFC 6455) for discord gateway communication."""

    def __init__(self, host: str, port: int = 443, path: str = "/") -> None:
        host_clean = host.replace("wss://", "").replace("https://", "").rstrip("/")
        if ":" in host_clean:
            h, p = host_clean.split(":", 1)
            self.host = h
            try:
                self.port = int(p)
            except ValueError:
                self.port = port
        else:
            self.host = host_clean
            self.port = port

        self.path = path
        self.sock: ssl.SSLSocket | None = None
        self.closed = True
        self._lock = threading.RLock()
        self._rx_buf = bytearray()

    def connect(self) -> None:
        self._rx_buf.clear()
        raw_sock = socket.create_connection((self.host, self.port), timeout=15)
        ctx = ssl.create_default_context()
        self.sock = ctx.wrap_socket(raw_sock, server_hostname=self.host)
        sec_key = base64.b64encode(os.urandom(16)).decode("ascii")

        host_hdr = self.host if self.port == 443 else f"{self.host}:{self.port}"
        req = (
            f"GET {self.path} HTTP/1.1\r\n"
            f"Host: {host_hdr}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {sec_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: {USER_AGENT}\r\n\r\n"
        )
        self.sock.sendall(req.encode("utf-8"))

        header_data = b""
        while b"\r\n\r\n" not in header_data:
            chunk = self.sock.recv(4096)
            if not chunk:
                self.close()
                raise ConnectionError("failed handshake")
            header_data += chunk

        hdr_end = header_data.find(b"\r\n\r\n")
        head_bytes = header_data[:hdr_end]
        leftover = header_data[hdr_end + 4:]
        if leftover:
            self._rx_buf.extend(leftover)

        first_line = head_bytes.split(b"\r\n")[0].decode("utf-8", "ignore")
        if "101" not in first_line:
            self.close()
            raise ConnectionError(f"handshake rejected: {first_line}")
        self.closed = False

    def send(self, data: str) -> None:
        with self._lock:
            if self.closed or not self.sock:
                raise ConnectionError("socket closed")
            try:
                payload = data.encode("utf-8")
                length = len(payload)
                mask_key = os.urandom(4)

                header = bytearray([0x81])
                if length <= 125:
                    header.append(0x80 | length)
                elif length <= 65535:
                    header.append(0x80 | 126)
                    header.extend(length.to_bytes(2, "big"))
                else:
                    header.append(0x80 | 127)
                    header.extend(length.to_bytes(8, "big"))

                header.extend(mask_key)
                masked = bytearray(payload[i] ^ mask_key[i % 4] for i in range(length))
                self.sock.sendall(header + masked)
            except Exception as e:
                self.close()
                raise ConnectionError(f"socket write error: {e}") from e

    def send_binary(self, data: bytes) -> None:
        with self._lock:
            if self.closed or not self.sock:
                raise ConnectionError("socket closed")
            try:
                length = len(data)
                mask_key = os.urandom(4)
                header = bytearray([0x82])
                if length <= 125:
                    header.append(0x80 | length)
                elif length <= 65535:
                    header.append(0x80 | 126)
                    header.extend(length.to_bytes(2, "big"))
                else:
                    header.append(0x80 | 127)
                    header.extend(length.to_bytes(8, "big"))
                header.extend(mask_key)
                masked = bytearray(data[i] ^ mask_key[i % 4] for i in range(length))
                self.sock.sendall(header + masked)
            except Exception as e:
                self.close()
                raise ConnectionError(f"socket write error: {e}") from e

    def _recv_exact(self, n: int) -> bytes:
        while len(self._rx_buf) < n:
            if not self.sock:
                raise ConnectionError("socket closed during read")
            chunk = self.sock.recv(max(4096, n - len(self._rx_buf)))
            if not chunk:
                raise ConnectionError("socket closed during read")
            self._rx_buf.extend(chunk)
        out = bytes(self._rx_buf[:n])
        del self._rx_buf[:n]
        return out

    def recv(self, timeout: float = 5.0) -> dict | None:
        if self.closed or not self.sock:
            return None
        deadline = time.monotonic() + max(0.05, timeout)
        frag_buf = bytearray()
        frag_op = 0
        while True:
            try:
                has_buffered = len(self._rx_buf) > 0 or (hasattr(self.sock, "pending") and self.sock.pending() > 0)
                if not has_buffered:
                    rem = deadline - time.monotonic()
                    if rem <= 0:
                        return None
                    r, _, _ = select.select([self.sock], [], [], rem)
                    if not r:
                        return None
                head = self._recv_exact(2)
            except Exception:
                self.close()
                return None

            fin = (head[0] & 0x80) != 0
            opcode = head[0] & 0x0F
            if opcode == 0x8:
                code = 0
                reason = ""
                try:
                    c_len = head[1] & 0x7F
                    if c_len == 126:
                        c_len = int.from_bytes(self._recv_exact(2), "big")
                    if c_len >= 2:
                        p = self._recv_exact(c_len)
                        code = struct.unpack(">H", p[:2])[0]
                        reason = p[2:].decode("utf-8", "ignore")
                except Exception:
                    pass
                self.close()
                return {"op": "close", "code": code, "reason": reason}

            length = head[1] & 0x7F
            try:
                if length == 126:
                    length = int.from_bytes(self._recv_exact(2), "big")
                elif length == 127:
                    length = int.from_bytes(self._recv_exact(8), "big")
                payload = self._recv_exact(length)
            except Exception:
                self.close()
                return None

            if opcode == 0x9:
                try:
                    with self._lock:
                        if self.sock and not self.closed:
                            pong = bytearray([0x8A, 0x80])
                            pong.extend(os.urandom(4))
                            self.sock.sendall(pong)
                except Exception:
                    self.close()
                return {"op": "ping"}
            if opcode == 0xA:
                continue

            if opcode != 0x0:
                if fin and not frag_buf:
                    if opcode == 0x2:
                        return {"op": "binary", "data": payload}
                    try:
                        return json.loads(payload.decode("utf-8"))
                    except Exception:
                        self.close()
                        return None
                frag_op = opcode
                frag_buf = bytearray(payload)
            else:
                frag_buf.extend(payload)

            if fin and frag_buf:
                full = bytes(frag_buf)
                cur_op = frag_op
                frag_buf.clear()
                if cur_op == 0x2:
                    return {"op": "binary", "data": full}
                try:
                    return json.loads(full.decode("utf-8"))
                except Exception:
                    self.close()
                    return None

    def close(self) -> None:
        self.closed = True
        with self._lock:
            self._rx_buf.clear()
            if self.sock:
                try:
                    self.sock.close()
                except Exception:
                    pass
                self.sock = None


class MediaStreamPump:
    def __init__(self, voice_conn: "VoiceConnection", video_path: str, console: Console) -> None:
        self.conn = voice_conn
        self.video_path = video_path
        self.console = console
        self.running = False
        self.v_proc: subprocess.Popen | None = None
        self.a_proc: subprocess.Popen | None = None
        self.v_thread: threading.Thread | None = None
        self.a_thread: threading.Thread | None = None

    def _send_rtcp_sr(self, cipher: AESGCM, ssrc: int, rtp_ts: int, pkt_count: int, byte_count: int) -> None:
        now_wall = time.time()
        ntp_now = now_wall + 2208988800.0
        ntp_msw = int(ntp_now)
        ntp_lsw = int((ntp_now - ntp_msw) * 0x100000000) & 0xFFFFFFFF
        header = struct.pack(">BBHI", 0x80, 200, 6, ssrc)
        payload = struct.pack(">IIIII", ntp_msw, ntp_lsw, rtp_ts & 0xFFFFFFFF, pkt_count & 0xFFFFFFFF, byte_count & 0xFFFFFFFF)
        with self.conn._nonce_lock:
            self.conn.nonce_counter += 1
            cnt = self.conn.nonce_counter
        nonce = struct.pack(">I", cnt) + b"\x00" * 8
        enc_sr = cipher.encrypt(nonce, payload, header)
        rtcp_packet = header + enc_sr + struct.pack(">I", cnt)
        try:
            self.conn.udp_sock.sendto(rtcp_packet, (self.conn.voice_ip, self.conn.voice_port))
        except Exception:
            pass

    def start(self) -> bool:
        if not os.path.exists(self.video_path):
            self.console.warn("stream", f"video file not found at {self.video_path}, falling back to silence")
            return False
        if not HAS_CRYPTO:
            self.console.err("crypto", "cryptography package is missing — live video streaming will NOT work! Run: pip install -r requirements.txt")
            return False
        if not self.conn.secret_key or not self.conn.udp_sock:
            self.console.warn("stream", "encryption key or udp socket missing, falling back to silence")
            return False
        try:
            if sys.platform == "win32":
                try:
                    import ctypes
                    ctypes.windll.winmm.timeBeginPeriod(1)
                except Exception:
                    pass
            self.running = True
            v_cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-stream_loop", "-1", "-i", self.video_path,
                "-r", "30",
                "-vf", "scale=848:480",
                "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
                "-threads", "1",
                "-b:v", "1200k", "-maxrate", "1200k", "-bufsize", "2400k",
                "-g", "30", "-keyint_min", "30", "-sc_threshold", "0",
                "-bf", "0", "-b_strategy", "0", "-flags", "+low_delay",
                "-force_key_frames", "expr:gte(t,n_forced*1)",
                "-profile:v", "baseline", "-level", "3.1",
                "-x264opts", "b-pyramid=0:bframes=0:ref=1:no-scenecut=1:keyint=30:min-keyint=30",
                "-pix_fmt", "yuv420p",
                "-bsf:v", "h264_mp4toannexb,dump_extra=freq=keyframe,h264_metadata=aud=insert",
                "-an", "-f", "h264", "pipe:1"
            ]
            a_cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-stream_loop", "-1", "-i", self.video_path,
                "-vn", "-c:a", "libopus", "-ar", "48000", "-ac", "2", "-b:a", "64k",
                "-frame_duration", "20",
                "-f", "opus", "pipe:1"
            ]
            self.v_proc = subprocess.Popen(v_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1048576)
            self.a_proc = subprocess.Popen(a_cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=65536)

            self.v_thread = threading.Thread(target=self._pump_video, daemon=True)
            self.a_thread = threading.Thread(target=self._pump_audio, daemon=True)
            self.v_thread.start()
            self.a_thread.start()
            self.console.ok("stream", f"transmitting real video and audio from {os.path.basename(self.video_path)} (loop enabled)")
            return True
        except Exception as exc:
            self.console.err("stream", f"failed to start ffmpeg pump: {exc}")
            self.stop()
            return False

    def _pump_video(self) -> None:
        cipher = AESGCM(self.conn.secret_key[:32])
        v_seq = random.randint(0, 0x7FFF)
        v_ts = random.randint(0, 0x7FFFFFFF)
        video_ssrc = self.conn.video_ssrc or (self.conn.ssrc + 1)
        buf = bytearray()
        cur_frame: list[bytes] = []
        next_time = time.monotonic()
        frame_interval = 1.0 / 30.0
        v_pkts = 0
        v_bytes = 0
        last_sr = time.monotonic()

        def send_frame(nalus: list[bytes]) -> None:
            nonlocal v_seq, v_ts, next_time, v_pkts, v_bytes, last_sr
            if not nalus or not self.running:
                return

            if HAS_DAVE and self.conn.dave_encryptor and not self.conn.dave_encryptor.is_passthrough_mode():
                try:
                    annex_b = b"".join(b"\x00\x00\x00\x01" + n for n in nalus)
                    enc_frame = self.conn.dave_encryptor.encrypt(dave.MediaType.video, video_ssrc, annex_b)
                    if enc_frame is not None:
                        parsed_nalus = []
                        ebuf = bytearray(enc_frame)
                        while True:
                            p4 = ebuf.find(b"\x00\x00\x00\x01", 4)
                            p3 = ebuf.find(b"\x00\x00\x01", 3)
                            poss = [x for x in (p4, p3) if x != -1]
                            if not poss:
                                sc = 4 if ebuf.startswith(b"\x00\x00\x00\x01") else (3 if ebuf.startswith(b"\x00\x00\x01") else 0)
                                rem = bytes(ebuf[sc:])
                                if rem:
                                    parsed_nalus.append(rem)
                                break
                            next_p = min(poss)
                            nal = bytes(ebuf[:next_p])
                            ebuf = ebuf[next_p:]
                            sc = 4 if nal.startswith(b"\x00\x00\x00\x01") else 3
                            rem = nal[sc:]
                            if rem:
                                parsed_nalus.append(rem)
                        if parsed_nalus:
                            nalus = parsed_nalus
                except Exception:
                    pass

            for n_idx, data in enumerate(nalus):
                is_last_nalu = (n_idx == len(nalus) - 1)
                hdr = data[0]
                ntype = hdr & 0x1F

                if len(data) <= 1100:
                    marker = 0x80 if is_last_nalu else 0x00
                    rtp_hdr = struct.pack(">BBHII", 0x90, marker | 101, v_seq & 0xFFFF, v_ts & 0xFFFFFFFF, video_ssrc)
                    packet_header = rtp_hdr + b"\xbe\xde\x00\x01"
                    plaintext = b"\x51\x00\x00\x00" + data
                    with self.conn._nonce_lock:
                        self.conn.nonce_counter += 1
                        cnt = self.conn.nonce_counter
                    nonce = struct.pack(">I", cnt) + b"\x00" * 8
                    enc = cipher.encrypt(nonce, plaintext, packet_header)
                    packet = packet_header + enc + struct.pack(">I", cnt)
                    try:
                        self.conn.udp_sock.sendto(packet, (self.conn.voice_ip, self.conn.voice_port))
                        v_pkts += 1
                        v_bytes += len(packet)
                    except Exception:
                        pass
                    v_seq = (v_seq + 1) & 0xFFFF
                else:
                    fnri = hdr & 0xE0
                    fu_ind = fnri | 28
                    body = data[1:]
                    csize = 1100
                    total_chunks = (len(body) + csize - 1) // csize
                    for idx in range(total_chunks):
                        c = body[idx * csize : (idx + 1) * csize]
                        if idx == 0:
                            fu_hdr = 0x80 | ntype
                        elif idx == total_chunks - 1:
                            fu_hdr = 0x40 | ntype
                        else:
                            fu_hdr = ntype
                        fu_payload = bytes([fu_ind, fu_hdr]) + c
                        is_last_packet = is_last_nalu and (idx == total_chunks - 1)
                        marker = 0x80 if is_last_packet else 0x00
                        rtp_hdr = struct.pack(">BBHII", 0x90, marker | 101, v_seq & 0xFFFF, v_ts & 0xFFFFFFFF, video_ssrc)
                        packet_header = rtp_hdr + b"\xbe\xde\x00\x01"
                        plaintext = b"\x51\x00\x00\x00" + fu_payload
                        with self.conn._nonce_lock:
                            self.conn.nonce_counter += 1
                            cnt = self.conn.nonce_counter
                        nonce = struct.pack(">I", cnt) + b"\x00" * 8
                        enc = cipher.encrypt(nonce, plaintext, packet_header)
                        packet = packet_header + enc + struct.pack(">I", cnt)
                        try:
                            self.conn.udp_sock.sendto(packet, (self.conn.voice_ip, self.conn.voice_port))
                            v_pkts += 1
                            v_bytes += len(packet)
                        except Exception:
                            pass
                        v_seq = (v_seq + 1) & 0xFFFF
            v_ts = (v_ts + 3000) & 0xFFFFFFFF
            now = time.monotonic()
            if now - last_sr >= 1.0:
                self._send_rtcp_sr(cipher, video_ssrc, v_ts, v_pkts, v_bytes)
                last_sr = now
            delay = next_time - now
            if delay > 0:
                time.sleep(delay)
            elif delay < -0.1:
                next_time = now
            next_time += frame_interval

        while self.running and self.v_proc and self.v_proc.stdout:
            try:
                chunk = self.v_proc.stdout.read(4096)
                if not chunk:
                    break
                buf.extend(chunk)
                while True:
                    p4 = buf.find(b"\x00\x00\x00\x01", 4)
                    p3 = buf.find(b"\x00\x00\x01", 3)
                    positions = [p for p in (p4, p3) if p != -1]
                    if not positions:
                        break
                    next_pos = min(positions)
                    nalu = bytes(buf[:next_pos])
                    buf = buf[next_pos:]
                    sc_len = 4 if nalu.startswith(b"\x00\x00\x00\x01") else 3
                    data = nalu[sc_len:]
                    if not data:
                        continue
                    ntype = data[0] & 0x1F
                    if ntype == 9:
                        if cur_frame:
                            send_frame(cur_frame)
                            cur_frame = []
                    else:
                        cur_frame.append(data)
            except Exception:
                break
        if cur_frame:
            send_frame(cur_frame)

    def _pump_audio(self) -> None:
        cipher = AESGCM(self.conn.secret_key[:32])
        a_seq = random.randint(0, 0x7FFF)
        a_ts = random.randint(0, 0x7FFFFFFF)
        buf = bytearray()
        next_time = time.monotonic()
        a_pkts = 0
        a_bytes = 0
        last_a_sr = time.monotonic()
        while self.running and self.a_proc and self.a_proc.stdout:
            try:
                chunk = self.a_proc.stdout.read(4096)
                if not chunk:
                    break
                buf.extend(chunk)
                while len(buf) >= 27:
                    if buf[:4] != b"OggS":
                        idx = buf.find(b"OggS")
                        if idx == -1:
                            buf.clear()
                            break
                        buf = buf[idx:]
                        if len(buf) < 27:
                            break
                    n_segs = buf[26]
                    if len(buf) < 27 + n_segs:
                        break
                    seg_table = buf[27 : 27 + n_segs]
                    body_len = sum(seg_table)
                    if len(buf) < 27 + n_segs + body_len:
                        break
                    body = buf[27 + n_segs : 27 + n_segs + body_len]
                    buf = buf[27 + n_segs + body_len:]
                    offset = 0
                    cur_pkt = bytearray()
                    for s in seg_table:
                        cur_pkt.extend(body[offset : offset + s])
                        offset += s
                        if s < 255:
                            p = bytes(cur_pkt)
                            cur_pkt = bytearray()
                            if p.startswith(b"OpusHead") or p.startswith(b"OpusTags"):
                                continue
                            if HAS_DAVE and self.conn.dave_encryptor and not self.conn.dave_encryptor.is_passthrough_mode():
                                try:
                                    enc_p = self.conn.dave_encryptor.encrypt(dave.MediaType.audio, self.conn.ssrc, p)
                                    if enc_p is not None:
                                        p = enc_p
                                except Exception:
                                    pass
                            rtp = struct.pack(">BBHII", 0x80, 120, a_seq & 0xFFFF, a_ts & 0xFFFFFFFF, self.conn.ssrc)
                            with self.conn._nonce_lock:
                                self.conn.nonce_counter += 1
                                cnt = self.conn.nonce_counter
                            nonce = struct.pack(">I", cnt) + b"\x00" * 8
                            enc = cipher.encrypt(nonce, p, rtp)
                            packet = rtp + enc + struct.pack(">I", cnt)
                            try:
                                self.conn.udp_sock.sendto(packet, (self.conn.voice_ip, self.conn.voice_port))
                                a_pkts += 1
                                a_bytes += len(packet)
                            except Exception:
                                pass
                            a_seq = (a_seq + 1) & 0xFFFF
                            a_ts = (a_ts + 960) & 0xFFFFFFFF
                            now = time.monotonic()
                            if now - last_a_sr >= 1.0:
                                self._send_rtcp_sr(cipher, self.conn.ssrc, a_ts, a_pkts, a_bytes)
                                last_a_sr = now
                            delay = next_time - now
                            if delay > 0:
                                time.sleep(delay)
                            elif delay < -0.1:
                                next_time = now
                            next_time += 0.020
            except Exception:
                break

    def stop(self) -> None:
        self.running = False
        if sys.platform == "win32":
            try:
                import ctypes
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass
        if self.v_proc:
            try:
                self.v_proc.terminate()
                self.v_proc.wait(timeout=1.0)
            except Exception:
                pass
            self.v_proc = None
        if self.a_proc:
            try:
                self.a_proc.terminate()
                self.a_proc.wait(timeout=1.0)
            except Exception:
                pass
            self.a_proc = None


class VoiceConnection:
    def __init__(
        self,
        endpoint: str,
        server_id: str,
        user_id: str,
        session_id: str,
        token: str,
        console: Console,
        label: str = "voice",
        is_stream: bool = False,
        stream_key: str = "",
        channel_id: str = "",
        group_id: str = "",
        known_users: set[str] | None = None,
    ) -> None:
        raw_ep = re.sub(r"^[a-z]+://", "", str(endpoint or "").strip())
        parsed_ep = urllib.parse.urlparse(f"wss://{raw_ep}") if raw_ep else None
        self.host = (parsed_ep.hostname if parsed_ep else None) or _host_of(endpoint)
        try:
            self.port = (parsed_ep.port if parsed_ep else None) or 443
        except ValueError:
            self.port = 443
        self.ws_base_path = ((parsed_ep.path if parsed_ep else "") or "").rstrip("/")
        self.endpoint = f"{self.host}:{self.port}{self.ws_base_path}"
        self.server_id = server_id
        self.user_id = user_id
        self.session_id = session_id
        self.token = token
        self.console = console
        self.label = label
        self.is_stream = is_stream
        self.stream_key = stream_key
        self.channel_id = channel_id
        self.group_id_override = group_id

        self.ws: MiniWebSocket | None = None
        self.udp_sock: socket.socket | None = None
        self.ssrc: int = 0
        self.video_ssrc: int = 0
        self.rtx_ssrc: int = 0
        self.voice_ip: str = ""
        self.voice_port: int = 0
        self.external_ip: str = ""
        self.external_port: int = 0
        self.secret_key: bytes = b""
        self.encryption_mode: str = ""
        self.media_session_id: str = ""
        self.seq_ack: int = -1
        self.viewer_pixel_demand: int = 0
        self.pixel_demand_any: bool = False
        self.rtc_connection_id: str = str(uuid.uuid4())
        self.heartbeat_interval: float = 5.0
        self.running: bool = False
        self.closed: bool = False
        self.nonce_counter: int = 0
        self._nonce_lock = threading.Lock()
        self._media_pump: MediaStreamPump | None = None
        self._hb_thread: threading.Thread | None = None
        self._audio_thread: threading.Thread | None = None
        self._keepalive_thread: threading.Thread | None = None
        self.connected_users: set[str] = {str(u) for u in (known_users or ()) if u}
        if user_id:
            self.connected_users.add(str(user_id))
        self.dave_session: Any = None
        self.dave_encryptor: Any = None
        self.dave_protocol_version: int = 0
        self.dave_ready: bool = False
        self.mls_failures: int = 0
        self._has_external_sender: bool = False
        self._last_external_sender: bytes | None = None
        self._mls_disabled: bool = False
        self.closed_code: int | None = None

    def _init_dave(self) -> None:
        if not HAS_DAVE or self._mls_disabled:
            return
        try:
            ver = self.dave_protocol_version if self.dave_protocol_version > 0 else 1
            if self.group_id_override and str(self.group_id_override).isdigit():
                gid = int(self.group_id_override)
            elif self.is_stream and str(self.server_id).isdigit():
                gid = int(self.server_id) - 1
            elif self.channel_id and str(self.channel_id).isdigit():
                gid = int(self.channel_id)
            elif str(self.server_id).isdigit():
                gid = int(self.server_id)
            else:
                gid = 0
            self.dave_session = dave.Session()
            self.dave_session.init(ver, gid, str(self.user_id))
            if self._last_external_sender:
                self.dave_session.set_external_sender(self._last_external_sender)
                self._has_external_sender = True
            self.dave_encryptor = dave.Encryptor()
            self.dave_encryptor.set_passthrough_mode(True)
            if self.ssrc:
                self.dave_encryptor.assign_ssrc_to_codec(self.ssrc, dave.Codec.opus)
            v_ssrc = self.video_ssrc or (self.ssrc + 1)
            self.dave_encryptor.assign_ssrc_to_codec(v_ssrc, dave.Codec.h264)
            pkg = self.dave_session.get_marshalled_key_package()
            if pkg and self.ws and not self.ws.closed:
                self.ws.send_binary(bytes([26]) + pkg)
        except Exception as exc:
            self.console.warn(self.label, f"DAVE init error: {exc}")

    def _update_dave_ratchet(self) -> None:
        if not HAS_DAVE or not self.dave_session:
            return
        try:
            if self.dave_protocol_version == 0:
                if self.dave_encryptor:
                    self.dave_encryptor.set_passthrough_mode(True)
                self.dave_ready = True
                return
            if self.dave_session.has_established_group():
                ratchet = self.dave_session.get_key_ratchet(str(self.user_id))
                if ratchet and self.dave_encryptor:
                    self.dave_encryptor.set_key_ratchet(ratchet)
                    self.dave_encryptor.set_passthrough_mode(False)
                    self.dave_ready = True
        except Exception as exc:
            self.console.warn(self.label, f"DAVE ratchet error: {exc}")

    def connect(self) -> bool:
        C = self.console
        ws_paths = [f"{self.ws_base_path}?v=8", f"{self.ws_base_path}/?v=8", "/?v=8"] if self.ws_base_path else ["/?v=8"]
        last_exc: Exception | None = None
        for ws_path in ws_paths:
            try:
                self.ws = MiniWebSocket(self.host, port=self.port, path=ws_path)
                self.ws.connect()
                last_exc = None
                break
            except Exception as exc:
                last_exc = exc
                self.ws = None
                if "404" not in str(exc):
                    break
        if last_exc is not None or not self.ws:
            C.err(self.label, f"ws connect failed: {last_exc}")
            return False

        msg = self._recv_op(8, timeout=10)
        if not msg:
            C.err(self.label, "no Hello from voice server")
            self.close()
            return False
        self.heartbeat_interval = min(msg.get("d", {}).get("heartbeat_interval", 5000) / 1000.0, 5.0)

        identify_d: dict[str, Any] = {
            "server_id": str(self.server_id),
            "user_id": str(self.user_id),
            "session_id": self.session_id,
            "token": self.token,
            "max_dave_protocol_version": dave.get_max_supported_protocol_version() if HAS_DAVE else 1,
        }
        if self.channel_id:
            identify_d["channel_id"] = str(self.channel_id)
        if self.is_stream:
            if self.stream_key:
                identify_d["stream_key"] = self.stream_key
            identify_d["video"] = True
            identify_d["streams"] = [
                {"type": "screen", "rid": "100", "quality": 100}
            ]
        self.ws.send(json.dumps({"op": 0, "d": identify_d}))

        msg = self._recv_op(2, timeout=10)
        if not msg:
            C.err(self.label, "no Ready from voice server")
            self.close()
            return False

        try:
            self.ws.send(json.dumps({"op": 16, "d": {}}))
        except Exception as exc:
            C.warn(self.label, f"voice op 16 send error: {exc}")

        d = msg.get("d", {})
        self.ssrc = d.get("ssrc", 0)
        streams = d.get("streams", [])
        if streams and isinstance(streams, list) and len(streams) > 0:
            st = streams[0]
            self.video_ssrc = st.get("ssrc", self.ssrc + 1)
            self.rtx_ssrc = st.get("rtx_ssrc", self.video_ssrc + 1)
        else:
            self.video_ssrc = self.ssrc + 1
            self.rtx_ssrc = self.ssrc + 2
        self.voice_ip = d.get("ip", "")
        self.voice_port = d.get("port", 0)
        modes = d.get("modes", [])

        preferred = [
            "aead_aes256_gcm_rtpsize",
            "aead_xchacha20_poly1305_rtpsize",
            "xsalsa20_poly1305_lite",
            "xsalsa20_poly1305",
        ]
        for mode in preferred:
            if mode in modes:
                self.encryption_mode = mode
                break
        if not self.encryption_mode and modes:
            self.encryption_mode = modes[0]

        if not self._udp_discovery():
            C.warn(self.label, "UDP discovery failed, using fallback IP")
            self.external_ip = "127.0.0.1"
            self.external_port = random.randint(10000, 60000)

        codecs = [
            {
                "name": "opus",
                "type": "audio",
                "priority": 1000,
                "payload_type": 120,
            },
        ]
        if self.is_stream:
            codecs.append({
                "name": "H264",
                "type": "video",
                "priority": 1000,
                "payload_type": 101,
                "rtx_payload_type": 102,
                "encode": True,
                "decode": True,
            })
            codecs.append({
                "name": "VP8",
                "type": "video",
                "priority": 2000,
                "payload_type": 103,
                "rtx_payload_type": 104,
                "encode": True,
                "decode": True,
            })

        self.ws.send(json.dumps({
            "op": 1,
            "d": {
                "protocol": "udp",
                "address": self.external_ip,
                "port": self.external_port,
                "mode": self.encryption_mode,
                "data": {
                    "address": self.external_ip,
                    "port": self.external_port,
                    "mode": self.encryption_mode,
                },
                "codecs": codecs,
                "rtc_connection_id": self.rtc_connection_id,
                "experiments": [],
            },
        }))

        msg = self._recv_op(4, timeout=10)
        if not msg or not (msg.get("d") or {}).get("secret_key"):
            C.err(self.label, "no Session Description (op 4) from media server")
            self.close()
            return False
        d = msg.get("d", {})
        self.secret_key = bytes(d.get("secret_key", []))
        self.encryption_mode = d.get("mode", self.encryption_mode)
        self.media_session_id = str(d.get("media_session_id") or self.media_session_id)
        a_codec = d.get("audio_codec", "opus")
        v_codec = d.get("video_codec", "none")
        self.dave_protocol_version = d.get("dave_protocol_version", 0)
        C.ok(self.label, f"media route ready (audio={a_codec}, video={v_codec}, mode={self.encryption_mode}, dave_v={self.dave_protocol_version})")
        if HAS_DAVE and self.dave_protocol_version > 0:
            self._init_dave()
        else:
            self.dave_ready = True

        self.running = True
        self._start_udp_keepalive()
        return True

    def _recv_op(self, target_op: int, timeout: float = 10) -> dict | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            remaining = max(0.1, deadline - time.time())
            msg = self.ws.recv(timeout=min(remaining, 2.0))
            if msg is None:
                if self.ws.closed:
                    return None
                continue
            if "seq" in msg and isinstance(msg.get("seq"), int):
                self.seq_ack = msg["seq"]
            if msg.get("op") == "close":
                C = self.console
                code = msg.get("code")
                reason = msg.get("reason")
                self.closed_code = code
                C.err(self.label, f"voice server closed: {code} ({reason})")
                return None
            if msg.get("op") == target_op:
                return msg
            if msg.get("op") == 3:
                self._send_heartbeat()
        return None

    def _send_heartbeat(self) -> None:
        if self.ws and not self.ws.closed:
            try:
                nonce = int(time.time() * 1000)
                self.ws.send(json.dumps({"op": 3, "d": {"t": nonce, "seq_ack": self.seq_ack}}))
            except Exception:
                pass

    def _start_udp_keepalive(self) -> None:
        def _ka() -> None:
            counter = 0
            while self.running and self.udp_sock:
                time.sleep(5.0)
                if not self.running or not self.udp_sock:
                    break
                counter += 1
                try:
                    self.udp_sock.sendto(struct.pack(">Q", counter), (self.voice_ip, self.voice_port))
                except Exception:
                    pass
        self._keepalive_thread = threading.Thread(target=_ka, daemon=True)
        self._keepalive_thread.start()

    def _udp_discovery(self) -> bool:
        try:
            self.udp_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            if sys.platform == "win32":
                try:
                    self.udp_sock.ioctl(0x9800000C, False)
                except Exception:
                    pass
            self.udp_sock.settimeout(5)
            packet = bytearray(74)
            struct.pack_into(">HHI", packet, 0, 0x0001, 70, self.ssrc)
            self.udp_sock.sendto(bytes(packet), (self.voice_ip, self.voice_port))
            data, _ = self.udp_sock.recvfrom(256)
            if len(data) < 74:
                return False
            ip_start = 8
            ip_end = data.index(0, ip_start)
            self.external_ip = data[ip_start:ip_end].decode("utf-8")
            self.external_port = struct.unpack_from(">H", data, 72)[0]
            return bool(self.external_ip)
        except Exception:
            if self.udp_sock:
                try:
                    self.udp_sock.close()
                except Exception:
                    pass
                self.udp_sock = None
            return False

    def start_heartbeat(self) -> None:
        def _loop():
            if str(self.user_id):
                self.connected_users.add(str(self.user_id))
            last_hb = time.time()
            while self.running and self.ws and not self.ws.closed:
                now = time.time()
                if now - last_hb >= self.heartbeat_interval:
                    self._send_heartbeat()
                    last_hb = now
                try:
                    msg = self.ws.recv(timeout=1.0)
                    if not msg:
                        continue
                    op = msg.get("op")
                    if "seq" in msg and isinstance(msg.get("seq"), int):
                        self.seq_ack = msg["seq"]
                    if op == 3:
                        self._send_heartbeat()
                        last_hb = time.time()
                    elif op == 4:
                        d = msg.get("d") or {}
                        if d.get("media_session_id"):
                            self.media_session_id = str(d["media_session_id"])
                    elif op == 15:
                        d = msg.get("d") or {}
                        total = sum(int(v or 0) for v in (d.get("pixelCounts") or {}).values())
                        if total != self.viewer_pixel_demand:
                            self.console.info(self.label, f"SFU viewer pixel demand: {total} (any={d.get('any')})")
                        self.viewer_pixel_demand = total
                        self.pixel_demand_any = bool(d.get("any"))
                    elif op == 11:
                        d = msg.get("d") or {}
                        for uid in d.get("user_ids", []):
                            self.connected_users.add(str(uid))
                        if str(self.user_id):
                            self.connected_users.add(str(self.user_id))
                    elif op == 12:
                        d = msg.get("d") or {}
                        if d.get("user_id"):
                            self.connected_users.add(str(d["user_id"]))
                    elif op == 13:
                        d = msg.get("d") or {}
                        self.connected_users.discard(str(d.get("user_id", "")))
                    elif op == 21:
                        d = msg.get("d") or {}
                        t_id = d.get("transition_id")
                        p_ver = d.get("protocol_version", 1)
                        self.dave_protocol_version = p_ver
                        if not self.dave_session:
                            self._init_dave()
                        if t_id is not None:
                            if t_id == 0:
                                self._init_dave()
                                self._update_dave_ratchet()
                            else:
                                try:
                                    self.ws.send(json.dumps({"op": 23, "d": {"transition_id": t_id}}))
                                except Exception:
                                    pass
                    elif op == 22:
                        d = msg.get("d") or {}
                        self._update_dave_ratchet()
                    elif op == 24:
                        d = msg.get("d") or {}
                        self.dave_protocol_version = d.get("protocol_version", 1)
                        self._init_dave()
                    elif op == "binary":
                        raw = msg.get("data", b"")
                        if len(raw) >= 3:
                            self.seq_ack = struct.unpack_from(">H", raw, 0)[0]
                            b_op = raw[2]
                            payload = raw[3:]
                            if self._mls_disabled:
                                continue
                            if not self.dave_session:
                                self._init_dave()
                            recognized = set(self.connected_users) | ({str(self.user_id)} if self.user_id else set())
                            if b_op == 25 and self.dave_session:
                                try:
                                    self._last_external_sender = payload
                                    self._has_external_sender = True
                                    self.dave_session.set_external_sender(payload)
                                except Exception as exc:
                                    self.console.warn(self.label, f"DAVE external sender error: {exc}")
                            elif b_op == 27 and self.dave_session:
                                if not self._has_external_sender:
                                    continue
                                try:
                                    commit = self.dave_session.process_proposals(payload, recognized)
                                    if commit and self.ws and not self.ws.closed:
                                        self.ws.send_binary(bytes([28]) + commit)
                                except Exception as exc:
                                    self.console.warn(self.label, f"DAVE process_proposals error: {exc}")
                            elif b_op == 29:
                                if not self._has_external_sender:
                                    continue
                                t_id = struct.unpack(">H", payload[:2])[0] if len(payload) >= 2 else 0
                                commit_failed = False
                                if self.dave_session:
                                    try:
                                        res = self.dave_session.process_commit(payload[2:])
                                        if isinstance(res, dave.RejectType):
                                            commit_failed = True
                                    except Exception:
                                        commit_failed = True
                                if commit_failed:
                                    self.mls_failures += 1
                                    if self.mls_failures >= 3:
                                        self._mls_disabled = True
                                        if self.dave_encryptor:
                                            self.dave_encryptor.set_passthrough_mode(True)
                                        self.dave_ready = True
                                        self.console.warn(self.label, "DAVE MLS commit rejected 3x — passthrough active")
                                    else:
                                        if t_id and self.ws and not self.ws.closed:
                                            try:
                                                self.ws.send(json.dumps({"op": 31, "d": {"transition_id": t_id}}))
                                            except Exception:
                                                pass
                                        self._init_dave()
                                else:
                                    self.mls_failures = 0
                                    if t_id and self.ws and not self.ws.closed:
                                        try:
                                            self.ws.send(json.dumps({"op": 23, "d": {"transition_id": t_id}}))
                                        except Exception:
                                            pass
                                    self._update_dave_ratchet()
                            elif b_op == 30:
                                if not self._has_external_sender:
                                    continue
                                t_id = struct.unpack(">H", payload[:2])[0] if len(payload) >= 2 else 0
                                welcome_failed = False
                                if self.dave_session:
                                    try:
                                        res = self.dave_session.process_welcome(payload[2:], recognized)
                                        if res is None:
                                            welcome_failed = True
                                    except Exception:
                                        welcome_failed = True
                                if welcome_failed:
                                    self.mls_failures += 1
                                    if self.mls_failures >= 3:
                                        self._mls_disabled = True
                                        if self.dave_encryptor:
                                            self.dave_encryptor.set_passthrough_mode(True)
                                        self.dave_ready = True
                                        self.console.warn(self.label, "DAVE MLS welcome rejected 3x — passthrough active")
                                    else:
                                        if t_id and self.ws and not self.ws.closed:
                                            try:
                                                self.ws.send(json.dumps({"op": 31, "d": {"transition_id": t_id}}))
                                            except Exception:
                                                pass
                                        self._init_dave()
                                else:
                                    self.mls_failures = 0
                                    if t_id and self.ws and not self.ws.closed:
                                        try:
                                            self.ws.send(json.dumps({"op": 23, "d": {"transition_id": t_id}}))
                                        except Exception:
                                            pass
                                    self._update_dave_ratchet()
                    elif op == "close":
                        code = msg.get("code")
                        reason = msg.get("reason")
                        self.closed_code = code
                        self.console.warn(self.label, f"voice server closed: {code} ({reason})")
                        self.running = False
                        self.closed = True
                        break
                except Exception:
                    pass

        self._hb_thread = threading.Thread(target=_loop, daemon=True)
        self._hb_thread.start()

    def send_speaking(self, speaking: bool = True, is_video: bool = True) -> None:
        if self.ws and not self.ws.closed:
            try:
                if self.is_stream:
                    mask = 2 if speaking else 0
                else:
                    mask = 5 if (speaking and is_video) else (1 if speaking else 0)
                self.ws.send(json.dumps({
                    "op": 5,
                    "d": {
                        "speaking": mask,
                        "delay": 0,
                        "ssrc": self.ssrc,
                    },
                }))
            except Exception:
                pass

    def start_media_stream(self, video_path: str) -> bool:
        if self._media_pump:
            self._media_pump.stop()
        self._media_pump = MediaStreamPump(self, video_path, self.console)
        return self._media_pump.start()

    def stop_media_stream(self) -> None:
        if self._media_pump:
            self._media_pump.stop()
            self._media_pump = None

    def start_silence_pump(self) -> None:
        if not self.udp_sock or not self.secret_key:
            return

        def _pump():
            seq = 0
            ts = 0
            while self.running:
                try:
                    if self._media_pump and self._media_pump.running:
                        time.sleep(1.0)
                        continue
                    if HAS_CRYPTO and "aes256_gcm" in self.encryption_mode:
                        self._send_encrypted_silence_gcm(seq, ts)
                    else:
                        keepalive = struct.pack(">I", seq) + b"\xc9"
                        try:
                            self.udp_sock.sendto(keepalive, (self.voice_ip, self.voice_port))
                        except Exception:
                            pass
                    seq = (seq + 1) & 0xFFFF
                    ts = (ts + 960) & 0xFFFFFFFF
                    time.sleep(1.0)
                except Exception:
                    break

        self._audio_thread = threading.Thread(target=_pump, daemon=True)
        self._audio_thread.start()

    def _send_encrypted_silence_gcm(self, seq: int, ts: int) -> None:
        if self._media_pump and self._media_pump.running:
            return
        if not self.udp_sock or not self.secret_key:
            return
        try:
            rtp_header = struct.pack(
                ">BBHII",
                0x80,
                0x78,
                seq & 0xFFFF,
                ts & 0xFFFFFFFF,
                self.ssrc,
            )
            with self._nonce_lock:
                self.nonce_counter += 1
                cnt = self.nonce_counter
            nonce = struct.pack(">I", cnt) + b"\x00" * 8
            cipher = AESGCM(self.secret_key[:32])
            encrypted = cipher.encrypt(nonce, OPUS_SILENCE, rtp_header)
            packet = rtp_header + encrypted + struct.pack(">I", cnt)
            self.udp_sock.sendto(packet, (self.voice_ip, self.voice_port))
        except Exception:
            pass

    def close(self) -> None:
        self.running = False
        self.closed = True
        self.stop_media_stream()
        if self.udp_sock:
            try:
                self.udp_sock.close()
            except Exception:
                pass
        if self.ws:
            self.ws.close()


PERMISSION_ADMINISTRATOR = 1 << 3
PERMISSION_STREAM = 1 << 9
PERMISSION_VIEW_CHANNEL = 1 << 10
PERMISSION_CONNECT = 1 << 20

def _discord_api_get(url: str, token: str, super_props: str = "") -> tuple[int, dict]:
    """Helper to perform GET request to Discord REST API."""
    headers = {
        "authorization": token,
        "user-agent": _ua_from_super_props(super_props),
    }
    if super_props:
        headers["x-super-properties"] = super_props
    status, data, _ = RATE_LIMITER.request_json(
        url,
        method="GET",
        headers=headers,
        token=token,
        timeout=10,
    )
    return status, data


def format_timer(seconds: float | int) -> str:
    total_secs = max(0, int(seconds))
    h = total_secs // 3600
    m = (total_secs % 3600) // 60
    s = total_secs % 60
    return f"{h:02d}h:{m:02d}m:{s:02d}s"


def extract_channel_id(raw_input: str) -> str:
    raw = (raw_input or "").strip()
    m = re.search(r"channels/(?:\d+|@me)/(\d{17,21})", raw)
    if m:
        return m.group(1)
    all_snowflakes = re.findall(r"\d{17,21}", raw)
    if all_snowflakes:
        return all_snowflakes[-1]
    return raw


def validate_stream_target(
    token: str,
    super_props: str,
    channel_id: str,
    console: Console,
    guild_id: str = "",
) -> tuple[bool, str, str]:
    C = console

    cid = extract_channel_id(channel_id)
    if not cid.isdigit():
        C.err("channel", f"invalid channel ID format: '{channel_id}' (must be numeric digits or discord channel link)")
        return False, "", "invalid channel id format"

    status, user_data = _discord_api_get("https://discord.com/api/v9/users/@me", token, super_props)
    if status == 401:
        C.err("auth", "authentication failed: your discord token is invalid or has expired (HTTP 401).")
        C.info(f"{C.GREY}please update your token using Option 4 or 5 in the menu.{C.RESET}")
        return False, "", "unauthorized"
    if status != 200:
        C.err("auth", f"could not reach discord API (HTTP {status}: {user_data.get('message', 'network error')})")
        return False, "", "api error"

    ch_status, ch_data = _discord_api_get(f"https://discord.com/api/v9/channels/{cid}", token, super_props)
    if ch_status in (403, 404):
        C.err("channel", f"channel not found ({cid})")
        C.err("channel", "either this channel does not exist or your account lacks access to view it.")
        return False, "", "channel not found"
    elif ch_status != 200:
        C.err("channel", f"channel lookup failed (HTTP {ch_status}: {ch_data.get('message', 'unknown error')})")
        return False, "", "channel lookup error"

    ch_name = ch_data.get("name", "channel")
    resolved_guild_id = str(ch_data.get("guild_id", ""))
    ch_type = ch_data.get("type")

    if not resolved_guild_id:
        C.err("channel", f"channel '{ch_name}' is not in a server (DM / Group DM channels not supported).")
        return False, "", "dm channel"

    if guild_id and str(guild_id) != resolved_guild_id:
        C.err("channel", f"channel mismatch: channel '{ch_name}' belongs to server {resolved_guild_id}, NOT {guild_id}.")
        return False, "", "channel guild mismatch"

    channel_type_names = {
        0: "Text Channel",
        2: "Voice Channel",
        4: "Category",
        5: "Announcement Channel",
        13: "Stage Channel",
        15: "Forum Channel",
    }
    if ch_type not in (2, 13):
        type_name = channel_type_names.get(ch_type, f"Type {ch_type}")
        C.err("channel", f"invalid channel type: '{ch_name}' is a {type_name}, NOT a Voice Channel.")
        C.info(f"{C.GREY}hint: right-click a voice channel (speaker icon) in Discord -> Copy Channel ID.{C.RESET}")
        return False, "", "not a voice channel"

    g_status, g_data = _discord_api_get(f"https://discord.com/api/v9/guilds/{resolved_guild_id}", token, super_props)
    if g_status in (403, 404):
        ug_status, ug_list = _discord_api_get("https://discord.com/api/v9/users/@me/guilds", token, super_props)
        guild_found = None
        if ug_status == 200 and isinstance(ug_list, list):
            guild_found = next((g for g in ug_list if str(g.get("id")) == resolved_guild_id), None)

        if not guild_found:
            C.err("server", f"server not found ({resolved_guild_id})")
            C.err("server", "either this server does not exist or your account is not a member of it.")
            return False, "", "server not found"
        guild_name = guild_found.get("name", "Server")
    elif g_status != 200:
        guild_name = "Server"
    else:
        guild_name = g_data.get("name", "Server")

    C.ok("server", f"server verified: {C.WHITE}{guild_name}{C.RESET} ({resolved_guild_id})")

    type_name = "Stage Channel" if ch_type == 13 else "Voice Channel"
    C.ok("channel", f"voice channel verified: {C.WHITE}#{ch_name}{C.RESET} ({type_name})")

    raw_perms = ch_data.get("permissions")
    if raw_perms is not None:
        try:
            perms = int(raw_perms)
            is_admin = bool(perms & PERMISSION_ADMINISTRATOR)
            can_view = is_admin or bool(perms & PERMISSION_VIEW_CHANNEL)
            can_connect = is_admin or bool(perms & PERMISSION_CONNECT)
            can_stream = is_admin or bool(perms & PERMISSION_STREAM)

            if not can_view:
                C.err("perms", f"missing permission: your account cannot view channel '#{ch_name}' (VIEW_CHANNEL missing).")
                return False, "", "cannot view channel"
            if not can_connect:
                C.err("perms", f"missing permission: your account cannot connect to channel '#{ch_name}' (CONNECT missing).")
                return False, "", "cannot connect"
            if not can_stream:
                C.err("perms", f"missing permission: your account cannot Go Live in channel '#{ch_name}' (STREAM / Video missing).")
                C.info(f"{C.GREY}hint: a server administrator must grant your role 'Video / Go Live' permission.{C.RESET}")
                return False, "", "cannot stream"

            C.ok("perms", f"permissions verified: {C.GREEN}View Channel ✓ · Connect ✓ · Go Live (Stream) ✓{C.RESET}")
            return True, resolved_guild_id, ch_name
        except Exception:
            pass

    C.ok("perms", "voice channel permissions check completed")
    return True, resolved_guild_id, ch_name



def _host_of(endpoint: str) -> str:
    return re.sub(r":\d+$", "", re.sub(r"/.*$", "", re.sub(r"^[a-z]+://", "", str(endpoint or ""))))


def _region_of(host: str) -> str | None:
    part = str(host or "").split(".")[0]
    m = re.match(r"^((?:c-)?[a-z]+)\d", part)
    if m:
        return m.group(1)
    cleaned = re.sub(r"-+$", "", re.sub(r"\d+$", "", part))
    return cleaned or None


def _backend_for(host: str) -> str:
    return STREAM_BACKEND if str(host or "").startswith("c-") else VOICE_BACKEND


def _check_discord_consent(token: str, super_props: str, console: Console) -> None:
    headers = {
        "authorization": token,
        "user-agent": _ua_from_super_props(super_props),
        "x-super-properties": super_props,
        "origin": "https://discord.com",
        "referer": "https://discord.com/channels/@me",
    }
    status, data, _ = RATE_LIMITER.request_json(CONSENT_URL, method="GET", headers=headers, token=token, timeout=10)
    if status == 200 and isinstance(data, dict):
        off = [k for k in ("personalization", "usage_statistics") if not (data.get(k) or {}).get("consented")]
        if off:
            console.warn("consent", f"DISABLED on Discord: {', '.join(off)} — Streaming badge WILL NOT COUNT until enabled!")
            console.warn("consent", "go to Discord Settings -> Data & Privacy -> turn ON Personalization & Usage Statistics.")
        else:
            console.ok("consent", "Discord Data & Privacy consent verified (personalization & usage_statistics ON)")


def _read_streaming_badge_progress(token: str, super_props: str) -> float | None:
    headers = {
        "authorization": token,
        "user-agent": _ua_from_super_props(super_props),
        "x-super-properties": super_props,
    }
    status, data, _ = RATE_LIMITER.request_json(BADGES_URL, method="GET", headers=headers, token=token, timeout=12)
    if status == 200 and isinstance(data, dict):
        for badge in data.get("badges") or []:
            if isinstance(badge, dict) and (badge.get("badge_id") == STREAMING_BADGE_ID or badge.get("name") == "Streaming"):
                prog = badge.get("progress") or []
                if prog and isinstance(prog[0], dict) and prog[0].get("current") is not None:
                    return float(prog[0]["current"])
    return None


def _grab_preview_jpeg(video_path: str | None) -> bytes | None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        return None
    inp = ["-ss", "1", "-i", video_path] if (video_path and os.path.exists(video_path)) else ["-f", "lavfi", "-i", "color=c=0x16161d:s=320x180:r=1"]
    cmd = [ffmpeg_bin, "-hide_banner", "-loglevel", "error", *inp, "-frames:v", "1", "-vf", "scale=320:-2", "-f", "image2", "-c:v", "mjpeg", "pipe:1"]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if res.returncode == 0 and res.stdout:
            return res.stdout
    except Exception:
        pass
    return None


def _upload_preview_loop(
    token: str,
    super_props: str,
    stream_key: str,
    video_path: str | None,
    alive_fn: Any,
    console: Console,
    cookie: str = "",
    on_frame_cb: Any = None,
) -> None:
    url = f"{STREAMS_URL}/{urllib.parse.quote(stream_key, safe='')}/preview"
    headers = {
        "authorization": token,
        "user-agent": _ua_from_super_props(super_props),
        "x-super-properties": super_props,
        "origin": "https://discord.com",
        "referer": "https://discord.com/channels/@me",
        "content-type": "application/json",
    }
    if cookie:
        headers["cookie"] = cookie
    for _ in range(3):
        if not alive_fn():
            return
        time.sleep(1.0)
    misses = 0
    upload_num = 0
    while alive_fn():
        jpg = _grab_preview_jpeg(video_path)
        if not jpg:
            misses += 1
            if misses >= 3:
                console.warn("preview", "frame grab failed 3 times (check ffmpeg/assets)")
                return
            for _ in range(15):
                if not alive_fn():
                    return
                time.sleep(1.0)
            continue
        misses = 0
        upload_num += 1
        thumb = "data:image/jpeg;base64," + base64.b64encode(jpg).decode("ascii")
        if on_frame_cb:
            try:
                on_frame_cb(thumb)
            except Exception:
                pass
        st_post, _, _ = RATE_LIMITER.request_bytes(
            url,
            method="POST",
            headers=headers,
            data=json.dumps({"thumbnail": thumb}).encode("utf-8"),
            token=token,
            timeout=12,
            max_retries=2,
        )
        if 200 <= st_post < 300:
            if upload_num == 1:
                console.ok("preview", f"stream thumbnail uploaded ({len(jpg)}B -> HTTP {st_post})")
        elif st_post > 0:
            console.warn("preview", f"thumbnail upload HTTP {st_post}")
        else:
            console.warn("preview", "thumbnail upload network error")
        RATE_LIMITER.request_bytes(
            f"{url}?version={int(time.time() * 1000)}",
            method="GET",
            headers={"authorization": token, "user-agent": _ua_from_super_props(super_props), "x-super-properties": super_props},
            token=token,
            timeout=12,
            max_retries=1,
            route_hint=f"GET discord.com/api/v9/streams/:stream_key/preview",
        )
        for _ in range(1200):
            if not alive_fn():
                return
            time.sleep(1.0)


class StreamScienceTracker:
    def __init__(self, state: State, session: Session, console: Console) -> None:
        self.state = state
        self.session = session
        self.console = console
        self.seq = random.randint(15, 34)
        self.launch_ts = int(time.time() * 1000)
        self._uuid_base = os.urandom(18) + b"\x00\x00"
        self.outbox: list[tuple[str, dict, int]] = []
        self._lock = threading.Lock()
        self.user_premium_tier = 0
        self.last_status = 0

    def _client_uuid(self, n: int) -> str:
        buf = bytearray(24)
        buf[:20] = self._uuid_base
        struct.pack_into("<I", buf, 20, max(0, n) & 0xFFFFFFFF)
        return base64.b64encode(bytes(buf)).decode("ascii")

    def refresh_user_premium(self) -> None:
        try:
            tok, tier = _read_analytics_token(self.state.token, self.session.super_props)
            self.state.analytics_token = tok
            self.state.fetched_at = int(time.time())
            self.state.save()
            self.user_premium_tier = tier
        except Exception:
            pass

    def post(self, events: list[tuple[str, dict, int]]) -> tuple[bool, int]:
        if self.state.is_stale:
            self.refresh_user_premium()
        if not self.state.analytics_token:
            return False, 0
        now_ms = int(time.time() * 1000)
        payload_events = []
        with self._lock:
            for ev_type, props, ago_ms in events:
                self.seq += 1
                n = self.seq
                track_ms = now_ms - ago_ms
                merged = {
                    "client_track_timestamp": track_ms,
                    "client_heartbeat_session_id": self.session.heartbeat_session,
                    "event_sequence_number": n,
                    **props,
                    "client_performance_memory": 0,
                    "accessibility_features": 524544,
                    "rendered_locale": "en-US",
                    "uptime_app": max(0, (track_ms - self.launch_ts) // 1000),
                    "launch_signature": self.session.launch_signature,
                    "client_rtc_state": props.get("client_rtc_state", "RTC_CONNECTED"),
                    "client_app_state": props.get("client_app_state", "focused"),
                    "client_viewport_width": 1100,
                    "client_viewport_height": 720,
                    "client_uuid": self._client_uuid(n - 3),
                    "client_send_timestamp": now_ms,
                }
                payload_events.append({"type": ev_type, "properties": merged})

        body = json.dumps({"token": self.state.analytics_token, "events": payload_events}).encode("utf-8")
        headers = {
            "authorization": self.state.token,
            "content-type": "application/json",
            "cookie": self.state.cookie,
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
            "user-agent": USER_AGENT,
            "x-super-properties": self.session.super_props,
        }
        status, _, _ = RATE_LIMITER.request_bytes(
            SCIENCE_URL,
            method="POST",
            headers=headers,
            data=body,
            token=self.state.token,
            timeout=12,
            max_retries=2,
        )
        self.last_status = status
        if status == 401:
            self.state.fetched_at = 0
        return status == 204, status

    def build_started_events(self, ctx: dict) -> list[tuple[str, dict, int]]:
        guild_id = ctx["guild_id"]
        channel_id = ctx["channel_id"]
        voice_host = ctx["voice_host"]
        stream_host = ctx["stream_host"]
        voice_msid = ctx["voice_msid"]
        stream_msid = ctx["stream_msid"]
        vrtc = ctx["vrtc"]
        srtc = ctx["srtc"]
        join_id = str(uuid.uuid4())
        vback = _backend_for(voice_host)
        sback = _backend_for(stream_host)
        vsc = ctx.get("voice_states", 1)
        ut = self.user_premium_tier
        gt = ctx.get("guild_tier", 0)

        def conn_seq(rtc_id: str, ctx_name: str, host: str, msid: str, j_id: str | None, serial: int, backend: str, state_name: str, agos: tuple[int, int, int]) -> list[tuple[str, dict, int]]:
            part = {"participant_type": "streamer"} if ctx_name == "stream" else {}
            aw, au, cn, ice, rc = random.randint(100, 400), random.randint(60, 250), random.randint(500, 900), random.randint(80, 300), random.randint(100, 320)
            total = aw + au + cn + ice + rc + random.randint(0, 12)
            return [
                ("voice_connection_connecting", {
                    "input_device": "Default", "input_device_count": 1, "output_device": "Default", "output_device_count": 1,
                    "camera_device": "Default", "camera_device_count": 1, "guild_id": guild_id, "channel_id": channel_id,
                    "rtc_connection_id": rtc_id, "hostname": host or None, "connect_count": 1, "context": ctx_name, "channel_type": 2,
                    **part, "is_muted": False, "join_voice_id": j_id, "connection_serial": serial, "client_rtc_state": state_name,
                }, agos[0]),
                ("voice_connection_success", {
                    "guild_id": guild_id, "channel_id": channel_id, "channel_type": 2, "rtc_connection_id": rtc_id, "context": ctx_name,
                    "voice_backend_version": backend, "rtc_worker_backend_version": RTC_WORKER, "hostname": host or None,
                    "port": 19302, "protocol": "webrtc", "cloudflare_best_region": None, "connect_time": total, "connect_count": 1,
                    "audio_subsystem": "standard", "audio_layer": "", "automatic_audio_subsystem": True, "media_session_id": msid,
                    **part, "join_voice_id": j_id, "is_camera_enabled": False, "video_supported": True,
                    "state_awaiting_endpoint_ms": aw, "state_authenticating_ms": au, "state_connecting_ms": cn, "state_disconnected_ms": 0,
                    "state_ice_checking_ms": ice, "state_no_route_ms": 0, "state_rtc_connecting_ms": rc, "state_rtc_disconnected_ms": 0,
                }, agos[1]),
                ("voice_connection_ttc_collected", {
                    "rtc_connection_id": rtc_id, "hostname": host or None, "time_1_creation_to_connect": aw,
                    "time_2_media_engine_connect": random.randint(5, 20), "time_5_scheduling_connected_callback": None,
                    "time_6_state_connected_to_end_measure": None, "connect_count": 1,
                    "rtc_connecting_native_connect": None, "rtc_connecting_native_codecs": None,
                    "rtc_connecting_native_crypto_modes": None, "select_protocol_duration_ms": random.randint(70, 180),
                }, agos[2]),
            ]

        vconn = conn_seq(vrtc, "default", voice_host, voice_msid, join_id, 0, vback, "AWAITING_ENDPOINT", (8818, 7304, 7304))
        sconn = conn_seq(srtc, "stream", stream_host, stream_msid, None, 1, sback, "RTC_CONNECTED", (1055, 0, 0))
        settings_ev = lambda ago: ("stream_settings_update", {
            "user_premium_tier": ut, "guild_premium_tier": gt, "stream_quality_user_premium_tier": 1 if ut else 0,
            "stream_quality_guild_premium_tier": 2, "stream_quality_preset": 3, "stream_quality_resolution": 480,
            "stream_quality_frame_rate": 30, "soundshare_enabled": True, "stream_drawing_enabled": True,
        }, ago)
        base = {"guild_id": guild_id, "channel_id": channel_id, "channel_type": 2}
        return [
            ("join_voice_channel", {
                "location": None, "channel_id": channel_id, "channel_type": 2, "channel_bitrate": 64000,
                "guild_id": guild_id, "game_name": "", "game_platform": None, "was_moved": False,
                "join_voice_id": join_id, "custom_status_count": 0, "voice_state_count": vsc, "video_stream_count": 0,
                "video_enabled": False, "client_rtc_state": "DISCONNECTED",
            }, 9264),
            vconn[0],
            ("media_session_joined", {
                **base, "rtc_connection_id": vrtc, "context": "default", "voice_backend_version": vback,
                "rtc_worker_backend_version": RTC_WORKER, "media_session_id": voice_msid, "client_rtc_state": "RTC_CONNECTING",
            }, 7594),
            vconn[1],
            vconn[2],
            settings_ev(4528),
            settings_ev(1732),
            ("video_input_toggled", {
                "video_input_type": "screen", "video_toggle_source": "app", "enabled_inputs": ["screen"], "preview_enabled": True,
                "video_input_resolution": 480, "video_input_frame_rate": 30, "soundshare_session": None,
                "share_game_name": None, "share_game_id": None, "quality_preset": 3, "game_platform": None, "game_name": None,
                "game_exe_name": None, "game_id": None, "channel_id": channel_id, "channel_type": 2, "guild_id": guild_id,
                "media_session_id": voice_msid, "voice_state_count": vsc, "video_stream_count": 0, "video_enabled": False,
            }, 1689),
            ("video_layout_toggled", {
                "video_layout": "pip", "channel_id": channel_id, "channel_type": 2, "guild_id": guild_id,
                "media_session_id": voice_msid, "voice_state_count": vsc, "video_stream_count": 0, "video_enabled": False,
                "game_name": None, "game_id": None,
            }, 1689),
            sconn[0],
            ("media_session_joined", {
                **base, "rtc_connection_id": srtc, "context": "stream", "voice_backend_version": sback,
                "rtc_worker_backend_version": RTC_WORKER, "media_session_id": stream_msid, "parent_media_session_id": voice_msid,
            }, 117),
            ("video_stream_started", {
                "channel_id": channel_id, "rtc_connection_id": srtc, "media_session_id": stream_msid,
                "parent_media_session_id": voice_msid, "sender_user_id": ctx["user_id"], "context": "stream",
                "guild_id": guild_id, "stream_region": ctx.get("stream_region") or _region_of(stream_host) or _region_of(voice_host),
                "stream_source_type": "window", "guild_region": _region_of(voice_host), "participant_type": "streamer",
                "video_layout": "theatre", "client_event_source": "APP", "voice_backend_version": sback,
                "rtc_worker_backend_version": RTC_WORKER, "video_input_resolution": 480, "video_input_frame_rate": 30,
                "soundshare_session": None, "share_game_name": None, "share_game_id": None, "quality_preset": 3,
                "connection_type": "unknown", "effective_connection_speed": "unknown", "source_location_stack": ["rtc panel"],
            }, 106),
            sconn[1],
            sconn[2],
        ]

    def send_dave_transition(self, ctx: dict, roster: int, since_ms: int) -> tuple[bool, int]:
        stream_host = ctx["stream_host"]
        props = {
            "guild_id": ctx["guild_id"], "channel_id": ctx["channel_id"], "channel_type": 2,
            "rtc_connection_id": ctx["srtc"], "context": "stream", "voice_backend_version": _backend_for(stream_host),
            "rtc_worker_backend_version": RTC_WORKER, "media_session_id": ctx["stream_msid"],
            "parent_media_session_id": ctx["voice_msid"], "sender_user_id": ctx["user_id"],
            "transition_id": 0, "protocol_version": 1, "start_to_init_duration": random.randint(600, 1200),
            "init_duration": random.randint(8, 25), "last_proposals_duration": random.randint(15, 45),
            "total_proposals_size": 250 * roster, "total_commit_welcome_size": 580 * roster,
            "commit_wait_duration": random.randint(25, 70), "commit_duration": random.randint(2, 8),
            "commit_size": 100 * roster + 3, "commit_error": False, "active_transition_count": 1,
            "time_since_creation": since_ms, "users_added_count": roster, "users_removed_count": 0,
            "roster_size_after": roster, "alone_wait_duration": 0,
            "time_to_dave_group_excluding_wait": since_ms + random.randint(800, 1300),
            "client_app_state": "unfocused",
        }
        return self.post([("secure_frames_transition", props, 0)])

    def build_ended_event(self, ctx: dict, seconds: float, max_viewers: int, zero_recv_sec: int) -> tuple[str, dict, int]:
        dur = max(1, round(seconds))
        enc = max(dur - 1, 0)
        slow = max(dur - 5, 0)
        fps = 30
        under_fps = lambda n: slow if n > fps else (round(slow * 0.8) if n == fps else 0)
        frames = max(0, round(fps * enc * 0.998))
        zeros = lambda names: {name: 0 for name in names}
        nulls = lambda names: {name: None for name in names}
        pcts = lambda pre, ps: [f"{pre}{p}" for p in ps]
        stream_host = ctx["stream_host"]
        voice_host = ctx["voice_host"]
        props = {
            "codec_asymmetric_session": False,
            "codec_h264_encode_duration_sec": enc,
            **zeros(["codec_h265_encode_duration_sec", "codec_vp8_encode_duration_sec", "codec_vp9_encode_duration_sec", "codec_av1_encode_duration_sec", "codec_unknown_encode_duration_sec", "duration_connection_type_wifi", "duration_connection_type_cellular", "duration_connection_type_ethernet", "duration_connection_type_bluetooth", "duration_connection_type_other"]),
            "duration_connection_type_unknown": enc,
            "duration_connection_type_none": 0,
            **zeros(["duration_effective_connection_speed_2g", "duration_effective_connection_speed_3g", "duration_effective_connection_speed_4g", "duration_effective_connection_speed_5g"]),
            "duration_effective_connection_speed_unknown": enc,
            "num_layout_changes": 0, "duration_layout_fullscreen": 0, "duration_layout_theatre": dur + 2,
            **zeros(["duration_layout_pip", "duration_layout_popout", "duration_layout_portrait", "duration_layout_landscape", "duration_layout_minimized"]),
            "target_fps": fps, "target_resolution_height": 480, "stream_settings_changed": False, "num_auto_quality_changes": 0,
            "duration": dur, "duration_aggregation": enc, "duration_stopped_receiving": 0,
            "duration_stream_under_8mbps": slow, "duration_stream_under_7mbps": slow, "duration_stream_under_6mbps": slow,
            "duration_stream_under_5mbps": slow, "duration_stream_under_4mbps": slow, "duration_stream_under_3mbps": slow,
            "duration_stream_under_2mbps": slow, "duration_stream_under_1_5mbps": slow, "duration_stream_under_1mbps": slow,
            "duration_stream_under_0_5mbps": slow, "duration_stream_at_0mbps": 0,
            "duration_fps_under_60": under_fps(60), "duration_fps_under_55": under_fps(55), "duration_fps_under_50": under_fps(50),
            "duration_fps_under_45": under_fps(45), "duration_fps_under_40": under_fps(40), "duration_fps_under_35": under_fps(35),
            "duration_fps_under_30": under_fps(30), "duration_fps_under_25": under_fps(25), "duration_fps_under_20": under_fps(20),
            "duration_fps_under_15": under_fps(15), "duration_fps_under_10": under_fps(10), "duration_fps_under_5": under_fps(5), "duration_fps_at_0": 0,
            "avg_resolution": 480, "avg_minor_resolution": 480, "avg_major_resolution": 848, "min_resolution_width": None, "min_resolution_height": None,
            "duration_resolution_under_720": slow, "duration_resolution_under_480": 0, "duration_resolution_under_360": 0,
            "num_pauses": 0, "duration_paused": 0, "duration_zero_receivers": zero_recv_sec, "duration_video_stopped": 0,
            **zeros(["duration_hq_simulcast_stream_watched", "duration_lq_simulcast_stream_watched", "duration_hq_simulcast_stream_eligible", "duration_lq_simulcast_stream_eligible", "num_quality_changes", "duration_window_occluded", "duration_incoming_video_stopped_for_occlusion", "num_window_occlusion_changes"]),
            "fps_percentile1": 29.4, "fps_percentile5": 29.6, "fps_percentile10": 29.7, "fps_percentile25": 29.8, "fps_percentile50": 29.9, "fps_percentile75": 30.0,
            **zeros(pcts("bitrate_percentile", [1, 5, 10, 25, 50, 75, 99])),
            **{k: 480 for k in pcts("resolution_percentile", [1, 5, 10, 25, 50, 75])},
            **zeros(pcts("inbound_bitrate_estimate_percentile", [1, 5, 10, 25, 50, 75, 99])),
            **zeros(pcts("local_want_percentile", [1, 5, 10, 25, 50, 75, 90, 95])),
            "average_local_want": 0, "duration_video_effect": 0, "cryptor_max_attempts": 0,
            **zeros(["duration_decoder_" + n for n in ("ffmpeg", "dav1d", "vp8_libvpx", "electron", "videotoolbox", "uncategorized", "unknown", "exynos", "webrtc", "qualcomm", "mediatek", "d3d11videodecoder", "android")]),
            **zeros(pcts("client_performance_cpu_percentile", [25, 50, 75, 90, 95]) + ["client_performance_cpu_mean"]),
            **zeros(pcts("client_performance_memory_percentile", [25, 50, 75, 90, 95]) + ["client_performance_memory_min", "client_performance_memory_max", "client_performance_memory_mean"]),
            **zeros(["sender_freeze_count", "sender_total_freezes_duration", "sender_total_frames_duration", "consecutive_static_color_frames_max"]),
            "avg_bitrate": 1200000, "avg_fps": fps, "num_bytes": frames * 4500, "num_packets_lost": 0, "num_packets": frames * 4, "num_frames": frames,
            **zeros(["num_frames_codec_error" + sfx for sfx in ("", "_no_output", "_timeout", "_generic", "_fallback", "_parameter", "_other")]),
            "time_to_first_frame_ms": random.randint(900, 1400), "num_frames_dropped": 0, "num_nacks": 0, "num_plis": 0, "qp_sum": None, "num_keyframes": max(1, enc),
            "cryptor_passthrough_count": 0, "cryptor_success_count": 0, "cryptor_failure_count": 0, "cryptor_duration": 0, "cryptor_attempts": 0,
            "cryptor_missing_key_count": 0, "cryptor_invalid_nonce_count": 0, "cryptor_failure_after_success_count": 0,
            **zeros(["encoder_quality_" + n for n in ("decode_errors", "decoder_reboots", "score_errors", "frame_drops", "size_mismatches")]),
            "unique_captured_fps": 29.85,
            "target_bitrate_network": 1200000, **{k: 1200000 for k in pcts("target_bitrate_network_percentile", [1, 5, 10, 25, 50, 75, 99])},
            "target_bitrate_max": 1200000, "outbound_bandwidth_estimate": 1200000,
            **{k: 0 for k in pcts("outbound_bandwidth_surplus_percentile", [1, 5, 10, 25, 50, 75, 99])},
            **zeros(["duration_encoder_" + n for n in ("nvidia_cuda", "nvidia_direct3d", "nvidia_vulkan", "openh264", "videotoolbox", "amd_direct3d", "amd_vaapi", "intel", "intel_direct3d", "intel_vaapi", "vp8_libvpx", "uncategorized", "wmf_chrome", "exynos", "qualcomm", "mediatek", "wmf_sw", "wmf_hw", "wmf_direct3d")]),
            "duration_encoder_unknown": enc, "average_encode_time_ms": f"{random.randint(20, 70) / 10:.1f}",
            **nulls(["average_encoder_vmaf_score", *pcts("encoder_vmaf_score_percentile", [1, 5, 10, 25, 50, 75]), "average_encoder_psnr_db", *pcts("encoder_psnr_db_percentile", [1, 5, 10, 25, 50, 75])]),
            "average_outbound_want": 100,
            **nulls(["frames_dropped_rate_limiter", "frames_dropped_encoder_queue", "frames_dropped_congestion_window", "frames_dropped_encoder"]),
            **zeros(["duration_hq_simulcast_stream_encoded", "duration_lq_simulcast_stream_encoded", "duration_both_simulcast_streams_encoded", "duration_fps_bandwidth_limited", "duration_resolution_bandwidth_limited"]),
            **nulls(pcts("video_entropy_percentile", [1, 5, 10, 25, 50, 75, 99])),
            **zeros(["soundshare_" + n for n in ("attach_requested_count", "capturing_count", "capture_stopped_count", "hooked_count", "recv_connect_count", "recv_disconnect_count", "recv_started_count", "recv_stopped_count", "recv_failed_count", "recv_format_count", "send_announce_count", "send_start_count", "send_stop_count", "malformed_trace_count", "audio_detected_count", "state_transition_detached_count", "state_transition_waiting_count", "state_transition_attached_count", "state_transition_started_count", "state_transition_playing_count", "state_transition_silence_count", "unknown_event_count", "first_pid", "last_pid", "unique_pids")]),
            "soundshare_first_session": None, "soundshare_last_session": None,
            "channel_id": ctx["channel_id"], "rtc_connection_id": ctx["srtc"], "media_session_id": ctx["stream_msid"],
            "parent_media_session_id": ctx["voice_msid"], "sender_user_id": ctx["user_id"], "context": "stream",
            "guild_id": ctx["guild_id"], "stream_region": ctx.get("stream_region") or _region_of(stream_host) or _region_of(voice_host),
            "stream_source_type": "window", "guild_region": "", "participant_type": "streamer", "video_layout": "theatre",
            "client_event_source": "APP", "voice_backend_version": _backend_for(stream_host), "rtc_worker_backend_version": RTC_WORKER,
            "clips_enabled": False, "clips_buffer_length": 30000, "bandwidth_estimation_experiment": None,
            "app_hardware_acceleration_enabled": True, "channel_type": 2, "max_viewers": max_viewers,
            "hostname": stream_host or None, "hardware_enabled": True, "device_performance_class": None,
            "soundshare_experimental": False, "quality_preset": 3, "discord_is_elevated": None, "reason": "stream-end",
            "sfu_migration": False, "sfu_gap_ms": 0, "num_sfu_migrations": 0, "sfu_address": ctx.get("sfu_address"),
            "client_rtc_state": "DISCONNECTED",
        }
        return ("video_stream_ended", props, 0)

    def send_stream_ended(self, ctx: dict, seconds: float, max_viewers: int, zero_recv_sec: int) -> bool:
        ev = self.build_ended_event(ctx, seconds, max_viewers, zero_recv_sec)
        ok, status = self.post([ev])
        if not ok and status == 0 and len(self.outbox) < 5:
            self.outbox.append((ev[0], ev[1], int(time.time() * 1000)))
        return ok

    def flush_outbox(self) -> None:
        if not self.outbox:
            return
        pending = list(self.outbox)
        self.outbox.clear()
        now_ms = int(time.time() * 1000)
        ok, status = self.post([(ty, props, max(0, now_ms - at_ms)) for ty, props, at_ms in pending])
        if not ok and status == 0:
            self.outbox = pending[:5]


class ViewerEngine:
    def __init__(self, token: str, console: Console) -> None:
        self.token = token.strip()
        self.console = console
        self.ws: MiniWebSocket | None = None
        self.running = False
        self.guild_id = ""
        self.channel_id = ""
        self.stream_key = ""
        self.user_id = ""
        self.username = ""
        self.gateway_session_id = ""
        self.voice_session_id = ""
        self.voice_conn: VoiceConnection | None = None
        self.stream_conn: VoiceConnection | None = None
        self.voice_ready = False
        self.stream_watching_media = False
        self.rtc_server_id = ""
        self.rtc_channel_id = ""
        self.strategy_idx = 0
        self.stream_ready_at = 0.0
        self.heartbeat_interval = 41.25
        self.sequence: int | None = None
        self._thread: threading.Thread | None = None
        self._watch_lock = threading.Lock()
        self._is_watching = False
        self._last_watch_req = 0.0
        self.known_users: set[str] = set()

    def start(self, guild_id: str, channel_id: str, known_users: set[str] | None = None) -> None:
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.known_users = {str(u) for u in (known_users or ()) if u}
        self.running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def watch(self, stream_key: str) -> None:
        self.stream_key = stream_key
        if not self.running or not self.ws or self.ws.closed:
            return
        if not self.voice_ready:
            return
        now = time.time()
        if self.stream_conn and not self.stream_conn.closed and self.stream_conn.running:
            return
        if now - self._last_watch_req < 8.0:
            return
        with self._watch_lock:
            self._last_watch_req = now
            try:
                self.ws.send(json.dumps({
                    "op": 20,
                    "d": {
                        "stream_key": stream_key,
                    },
                }))
                if not self._is_watching:
                    self._is_watching = True
                    self.console.ok("viewer", f"alt account ({self.username or 'alt'}) requested Opcode 20 STREAM_WATCH")
            except Exception:
                pass

    def _connect_viewer_voice(self, endpoint: str, token: str, guild_id: str) -> None:
        if self.voice_conn:
            try:
                self.voice_conn.close()
            except Exception:
                pass
            self.voice_conn = None
        self.voice_ready = False
        sid = self.voice_session_id or self.gateway_session_id
        conn = VoiceConnection(
            endpoint=endpoint,
            server_id=guild_id,
            user_id=self.user_id,
            session_id=sid,
            token=token,
            console=self.console,
            label="viewer_vc",
            is_stream=False,
            channel_id=self.channel_id,
            group_id=self.channel_id,
            known_users=set(self.known_users),
        )
        if conn.connect():
            conn.start_heartbeat()
            self.voice_conn = conn
            self.voice_ready = True
            self.console.ok("viewer", f"alt account voice + DAVE link established (ssrc={conn.ssrc})")
            if self.stream_key:
                time.sleep(3.5)
                self.watch(self.stream_key)
        else:
            self.console.warn("viewer", "alt voice connection failed; will retry on next voice update")

    def _connect_viewer_stream(self, endpoint: str, token: str) -> None:
        if self.stream_conn:
            try:
                self.stream_conn.close()
            except Exception:
                pass
            self.stream_conn = None
        self.stream_watching_media = False
        server_id = self.rtc_server_id or self.guild_id or self.channel_id
        sids = [s for s in (self.voice_session_id, self.gateway_session_id) if s]
        groups = []
        minus_one = str(int(self.rtc_server_id) - 1) if self.rtc_server_id.isdigit() else ""
        for g in (self.rtc_channel_id, minus_one, self.channel_id, self.rtc_server_id):
            if g and g not in groups:
                groups.append(g)
        combos = [(s, g) for g in (groups or [server_id]) for s in (sids or [self.gateway_session_id])]
        sid, gid = combos[self.strategy_idx % len(combos)]
        conn = VoiceConnection(
            endpoint=endpoint,
            server_id=str(server_id),
            user_id=self.user_id,
            session_id=sid,
            token=token,
            console=self.console,
            label="viewer_rtc",
            is_stream=True,
            stream_key=self.stream_key,
            channel_id=self.rtc_channel_id or self.channel_id,
            group_id=str(gid),
            known_users=set(self.known_users),
        )
        if conn.connect():
            conn.start_heartbeat()
            self.stream_conn = conn
            self.stream_watching_media = True
            self.console.ok("viewer", f"alt viewer stream + DAVE receiver active (group={gid})")
        else:
            self.strategy_idx += 1
            self.console.warn("viewer", "alt stream media connection failed; rotating strategy on retry")

    def _run(self) -> None:
        C = self.console
        while self.running:
            try:
                self.voice_ready = False
                self.stream_watching_media = False
                self.ws = MiniWebSocket(GATEWAY_URL, path="/?v=9&encoding=json")
                self.ws.connect()
                last_hb = time.time()
                while self.running and self.ws and not self.ws.closed:
                    now = time.time()
                    if now - last_hb > self.heartbeat_interval:
                        self.ws.send(json.dumps({"op": 1, "d": self.sequence}))
                        last_hb = now

                    msg = self.ws.recv(timeout=1.0)
                    if not msg:
                        continue
                    if isinstance(msg, dict) and msg.get("op") == "close":
                        break

                    op = msg.get("op")
                    s = msg.get("s")
                    t = msg.get("t")
                    d = msg.get("d") or {}

                    if s is not None:
                        self.sequence = s

                    if op == 10:
                        self.heartbeat_interval = d.get("heartbeat_interval", 41250) / 1000.0
                        last_hb = time.time()
                        props = _local_props()
                        hb_id = str(uuid.uuid4())
                        launch_id = str(uuid.uuid4())
                        props["client_launch_id"] = launch_id
                        props["launch_signature"] = str(uuid.uuid4())
                        props["client_heartbeat_session_id"] = hb_id
                        self._hb_id = hb_id
                        self._launch_id = launch_id
                        self.ws.send(json.dumps({
                            "op": 2,
                            "d": {
                                "token": self.token,
                                "capabilities": 16381,
                                "properties": props,
                                "presence": {
                                    "status": "online",
                                    "since": 0,
                                    "activities": [],
                                    "afk": False,
                                },
                                "compress": False,
                                "client_state": {"guild_versions": {}},
                            },
                        }))
                    elif op == 1:
                        self.ws.send(json.dumps({"op": 1, "d": self.sequence}))
                        last_hb = now
                    elif op == 0:
                        if t == "READY":
                            u = d.get("user") or {}
                            self.user_id = str(u.get("id", ""))
                            self.username = u.get("username", "alt")
                            self.gateway_session_id = d.get("session_id", "")
                            C.ok("viewer", f"alt account connected ({self.username})")
                            self.ws.send(json.dumps({
                                "op": 41,
                                "d": {
                                    "initialization_timestamp": int(time.time() * 1000),
                                    "session_id": getattr(self, "_hb_id", str(uuid.uuid4())),
                                    "client_launch_id": getattr(self, "_launch_id", str(uuid.uuid4())),
                                },
                            }))
                            self.ws.send(json.dumps({
                                "op": 4,
                                "d": {
                                    "guild_id": self.guild_id,
                                    "channel_id": self.channel_id,
                                    "self_mute": True,
                                    "self_deaf": False,
                                    "self_video": False,
                                    "flags": 2,
                                },
                            }))
                            C.ok("viewer", f"alt account joined voice channel #{self.channel_id}")
                        elif t == "READY_SUPPLEMENTAL":
                            for g in (d.get("guilds") or []):
                                if str(g.get("id")) == str(self.guild_id):
                                    for vs in (g.get("voice_states") or []):
                                        if str(vs.get("channel_id") or "") == str(self.channel_id) and vs.get("user_id"):
                                            u = str(vs["user_id"])
                                            self.known_users.add(u)
                                            if self.voice_conn:
                                                self.voice_conn.connected_users.add(u)
                        elif t == "VOICE_STATE_UPDATE":
                            vs_u = str(d.get("user_id") or "")
                            vs_c = str(d.get("channel_id") or "")
                            if vs_u and vs_c == str(self.channel_id):
                                self.known_users.add(vs_u)
                                if self.voice_conn:
                                    self.voice_conn.connected_users.add(vs_u)
                                if self.stream_conn:
                                    self.stream_conn.connected_users.add(vs_u)
                            if vs_u == str(self.user_id):
                                if d.get("session_id"):
                                    self.voice_session_id = str(d["session_id"])
                        elif t == "VOICE_SERVER_UPDATE":
                            ep = d.get("endpoint") or ""
                            tok = d.get("token") or ""
                            vg = str(d.get("guild_id") or self.guild_id)
                            if ep and tok and vg == str(self.guild_id):
                                threading.Thread(target=self._connect_viewer_voice, args=(ep, tok, vg), daemon=True).start()
                        elif t == "STREAM_CREATE":
                            key = d.get("stream_key", "")
                            if key and (not self.stream_key or key == self.stream_key):
                                self.rtc_server_id = str(d.get("rtc_server_id") or "")
                                self.rtc_channel_id = str(d.get("rtc_channel_id") or "")
                                if not self.stream_watching_media:
                                    def _delayed_watch(k: str) -> None:
                                        time.sleep(3.5)
                                        self.watch(k)
                                    threading.Thread(target=_delayed_watch, args=(key,), daemon=True).start()
                        elif t == "STREAM_SERVER_UPDATE":
                            key = d.get("stream_key", "")
                            ep = d.get("endpoint") or ""
                            tok = d.get("token") or ""
                            if ep and tok and (not self.stream_key or key == self.stream_key):
                                threading.Thread(target=self._connect_viewer_stream, args=(ep, tok), daemon=True).start()
                        elif t == "STREAM_DELETE":
                            key = d.get("stream_key", "")
                            if not self.stream_key or key == self.stream_key:
                                self.stream_watching_media = False
                                if self.stream_conn:
                                    try:
                                        self.stream_conn.close()
                                    except Exception:
                                        pass
                                    self.stream_conn = None
            except Exception:
                pass
            if not self.running:
                break
            time.sleep(3.0)

    def stop(self) -> None:
        self.running = False
        self.stream_watching_media = False
        self.voice_ready = False
        if self.ws and not self.ws.closed:
            try:
                if self.stream_key:
                    self.ws.send(json.dumps({"op": 19, "d": {"stream_key": self.stream_key}}))
            except Exception:
                pass
            try:
                self.ws.send(json.dumps({
                    "op": 4,
                    "d": {
                        "guild_id": self.guild_id,
                        "channel_id": None,
                        "self_mute": True,
                        "self_deaf": False,
                        "self_video": False,
                    },
                }))
            except Exception:
                pass
            try:
                self.ws.close()
            except Exception:
                pass
        if self.stream_conn:
            try:
                self.stream_conn.close()
            except Exception:
                pass
            self.stream_conn = None
        if self.voice_conn:
            try:
                self.voice_conn.close()
            except Exception:
                pass
            self.voice_conn = None


class GatewayStreamEngine:
    def __init__(self, state: State, session: Session, console: Console) -> None:
        self.state = state
        self.session = session
        self.console = console
        self.ws: MiniWebSocket | None = None
        self.voice_conn: VoiceConnection | None = None
        self.stream_conn: VoiceConnection | None = None
        self.running = False
        self.heartbeat_interval = 41.25
        self.sequence: int | None = None
        self.start_time = 0.0

        self.gateway_session_id = ""
        self.user_id = ""
        self.stream_key = ""

        self.voice_session_id = ""
        self.voice_token = ""
        self.voice_endpoint = ""
        self.voice_connected = False

        self.stream_token = ""
        self.stream_endpoint = ""
        self.rtc_server_id = ""
        self.stream_connected = False
        self.stream_ever_active = False
        self._stream_recreate_attempts = 0
        self._user_left_vc = False
        self._was_already_in_vc = False
        self._rejoining_voice = False
        self.viewer_engine: ViewerEngine | None = None

        self._status_thread: threading.Thread | None = None
        self._ticker_thread: threading.Thread | None = None

        self.guild_id = ""
        self.channel_id = ""
        self.channel_name = ""
        self.detected_guild_id = ""
        self.detected_channel_id = ""
        self.channel_members: set[str] = set()
        self.stream_viewer_ids: set[str] = set()
        self.counted_stream_seconds = 0.0
        self.last_tick_time = 0.0
        self.ready_received = threading.Event()
        self._cached_supplemental_guilds: list[dict] = []

        self.science = StreamScienceTracker(self.state, self.session, console)
        self.rtc_channel_id = ""
        self.stream_region = ""
        self.guild_premium_tier = 0
        self.science_ok = False
        self.science_status = 0
        self.cycle_started_at = 0.0
        self.cycle_ended_sent = False
        self.cycle_max_viewers = 0
        self.zero_recv_sec = 0.0
        self._science_ctx: dict | None = None
        self._science_started_at = 0.0
        self._science_retry_at = 0.0
        self._dave_sent = False
        self._dave_due_at = 0.0
        self._badge_start_hours: float | None = None
        self._badge_last_poll = 0.0
        self._cycle_lock = threading.Lock()
        self._preview_stop = threading.Event()
        self._preview_thread: threading.Thread | None = None
        self._rolling_over = False
        self._vc_lock = threading.Lock()
        self.voice_states_by_guild: dict[str, dict[str, dict]] = {}
        self.user_profiles: dict[str, dict] = {}
        self.user_presences: dict[str, dict] = {}
        self.voice_joined_at = 0.0
        self._subscribed_guilds: set[str] = set()
        self._last_op8_sync = 0.0
        self._last_vc_emit = 0.0
        self._stream_create_ev = threading.Event()
        self._stream_connecting = False
        self._stream_stalled_ticks = 0
        self._stream_rtc_generation = 0

    def _on_vc_state_changed(self) -> None:
        pass

    @staticmethod
    def _default_avatar_url(uid: str) -> str:
        try:
            idx = (int(uid) >> 22) % 6
        except Exception:
            idx = 0
        return f"https://cdn.discordapp.com/embed/avatars/{idx}.png"

    @classmethod
    def _build_avatar_url(cls, uid: str, avatar: str | None, guild_id: str = "", guild_avatar: str | None = None) -> str:
        if guild_id and guild_avatar:
            ext = "gif" if str(guild_avatar).startswith("a_") else "png"
            return f"https://cdn.discordapp.com/guilds/{guild_id}/users/{uid}/avatars/{guild_avatar}.{ext}?size=64"
        if avatar:
            ext = "gif" if str(avatar).startswith("a_") else "png"
            return f"https://cdn.discordapp.com/avatars/{uid}/{avatar}.{ext}?size=64"
        return cls._default_avatar_url(uid)

    def _ingest_user_obj(self, user_obj: dict | None, member_obj: dict | None = None, guild_id: str = "") -> None:
        u = user_obj if isinstance(user_obj, dict) else {}
        if isinstance(member_obj, dict) and isinstance(member_obj.get("user"), dict):
            u = member_obj["user"]
        uid = str(u.get("id") or "")
        if not uid:
            return
        with self._vc_lock:
            cur = dict(self.user_profiles.get(uid) or {"id": uid})
            if u.get("username"):
                cur["username"] = str(u["username"])
            if u.get("global_name") is not None:
                cur["global_name"] = str(u["global_name"] or "")
            if isinstance(member_obj, dict) and member_obj.get("nick") is not None:
                cur["nick"] = str(member_obj["nick"] or "")
            av_hash = u.get("avatar") or cur.get("avatar_hash") or ""
            if u.get("avatar"):
                cur["avatar_hash"] = str(u["avatar"])
            g_av = (member_obj or {}).get("avatar") or ""
            if g_av:
                cur["guild_avatar_hash"] = str(g_av)
            cur["avatar_url"] = self._build_avatar_url(uid, av_hash or None, guild_id, cur.get("guild_avatar_hash") or None)
            pg = u.get("primary_guild") or u.get("clan") or {}
            if isinstance(pg, dict) and pg.get("tag"):
                cur["clan_tag"] = str(pg.get("tag") or "")
                igid = str(pg.get("identity_guild_id") or "")
                ibadge = str(pg.get("badge") or "")
                if igid and ibadge:
                    cur["clan_badge_url"] = f"https://cdn.discordapp.com/clan-badges/{igid}/{ibadge}.png?size=32"
            self.user_profiles[uid] = cur

    def _ingest_presence_obj(self, pres_obj: dict | None) -> None:
        if not isinstance(pres_obj, dict):
            return
        u = pres_obj.get("user") if isinstance(pres_obj.get("user"), dict) else {}
        uid = str(u.get("id") or pres_obj.get("user_id") or "")
        if not uid:
            return
        if u.get("username") or u.get("avatar") or u.get("global_name"):
            self._ingest_user_obj(u)
        status = str(pres_obj.get("status") or "online")
        raw_acts = pres_obj.get("activities") or []
        parsed_acts: list[dict] = []
        primary_text = ""
        custom_text = ""
        for a in raw_acts:
            if not isinstance(a, dict):
                continue
            atype = int(a.get("type") or 0)
            aname = str(a.get("name") or "")
            adetails = str(a.get("details") or "")
            astate = str(a.get("state") or "")
            if atype == 4:
                if astate and not custom_text:
                    custom_text = astate
                parsed_acts.append({"type": 4, "name": aname, "state": astate, "details": adetails})
                continue
            prefix = {0: "Playing", 1: "Streaming", 2: "Listening to", 3: "Watching", 5: "Competing in"}.get(atype, "")
            label = f"{prefix} {aname}".strip() if aname else ""
            if atype == 2 and adetails:
                label = f"Listening to {adetails}" + (f" · {aname}" if aname and aname.lower() != "spotify" else "")
            if label and not primary_text:
                primary_text = label
            parsed_acts.append({"type": atype, "name": aname, "details": adetails, "state": astate})
        with self._vc_lock:
            self.user_presences[uid] = {
                "status": status,
                "activities": parsed_acts,
                "activity_text": primary_text or custom_text,
            }

    def _ingest_voice_state(self, gid: str, vs: dict) -> None:
        if not isinstance(vs, dict):
            return
        uid = str(vs.get("user_id") or "")
        if not uid or not gid:
            return
        if isinstance(vs.get("member"), dict):
            self._ingest_user_obj(vs["member"].get("user"), vs["member"], guild_id=gid)
        cid = str(vs.get("channel_id") or "")
        now = time.time()
        with self._vc_lock:
            gmap = self.voice_states_by_guild.setdefault(gid, {})
            if not cid:
                gmap.pop(uid, None)
                return
            prev = gmap.get(uid) or {}
            joined_at = prev.get("joined_at") if prev.get("channel_id") == cid else now
            gmap[uid] = {
                "user_id": uid,
                "channel_id": cid,
                "self_mute": bool(vs.get("self_mute")),
                "self_deaf": bool(vs.get("self_deaf")),
                "self_stream": bool(vs.get("self_stream")),
                "self_video": bool(vs.get("self_video")),
                "mute": bool(vs.get("mute")),
                "deaf": bool(vs.get("deaf")),
                "suppress": bool(vs.get("suppress")),
                "request_to_speak": bool(vs.get("request_to_speak_timestamp")),
                "joined_at": joined_at or now,
            }

    def _subscribe_guild(self, guild_id: str) -> None:
        if not guild_id or not self.ws or self.ws.closed:
            return
        if guild_id in self._subscribed_guilds:
            return
        self._subscribed_guilds.add(guild_id)
        try:
            self.ws.send(json.dumps({
                "op": 14,
                "d": {
                    "guild_id": guild_id,
                    "typing": False,
                    "threads": False,
                    "activities": True,
                },
            }))
        except Exception:
            pass

    def request_vc_sync(self, guild_id: str = "", channel_id: str = "") -> None:
        gid = str(guild_id or self.guild_id or "").strip()
        cid = str(channel_id or self.channel_id or "").strip()
        if not gid or not self.ws or self.ws.closed:
            return
        self._subscribe_guild(gid)
        now = time.time()
        if now - self._last_op8_sync < 4.0:
            return
        self._last_op8_sync = now
        with self._vc_lock:
            gmap = self.voice_states_by_guild.get(gid) or {}
            if cid:
                uids = [u for u, st in gmap.items() if st.get("channel_id") == cid]
            else:
                uids = list(gmap.keys())
        if self.user_id and str(self.user_id) not in uids:
            uids.append(str(self.user_id))
        if self.viewer_engine and self.viewer_engine.user_id and str(self.viewer_engine.user_id) not in uids:
            uids.append(str(self.viewer_engine.user_id))
        uids = [u for u in uids if str(u).isdigit()]
        if not uids:
            return
        try:
            self.ws.send(json.dumps({
                "op": 8,
                "d": {
                    "guild_id": gid,
                    "user_ids": uids[:100],
                    "presences": True,
                },
            }))
        except Exception:
            pass

    def get_channel_explorer_state(self, guild_id: str = "", channel_id: str = "") -> dict[str, Any]:
        gid = str(guild_id or self.guild_id or "")
        cid = str(channel_id or self.channel_id or "")
        now = time.time()
        with self._vc_lock:
            gmap = dict(self.voice_states_by_guild.get(gid) or {})
            profiles = dict(self.user_profiles)
            presences = dict(self.user_presences)
        channel_counts: dict[str, int] = {}
        users_in_channel: dict[str, dict[str, Any]] = {}
        for uid, vst in gmap.items():
            vc_id = str(vst.get("channel_id") or "")
            if vc_id:
                channel_counts[vc_id] = channel_counts.get(vc_id, 0) + 1
            if cid and vc_id == cid:
                users_in_channel[uid] = dict(vst)
        if gid == str(self.guild_id) and cid and cid == str(self.channel_id):
            if self.user_id and str(self.user_id) not in users_in_channel and (self.voice_connected or self.stream_connected):
                users_in_channel[str(self.user_id)] = {
                    "user_id": str(self.user_id),
                    "channel_id": cid,
                    "self_mute": False,
                    "self_deaf": False,
                    "self_stream": bool(self.stream_connected),
                    "self_video": False,
                    "mute": False,
                    "deaf": False,
                    "suppress": False,
                    "request_to_speak": False,
                    "joined_at": self.voice_joined_at or self.start_time or now,
                }
            if str(self.user_id) in users_in_channel and self.stream_connected:
                users_in_channel[str(self.user_id)]["self_stream"] = True
            for mem_id in list(self.channel_members) + list(self.stream_viewer_ids):
                m_str = str(mem_id)
                if m_str and m_str not in users_in_channel:
                    users_in_channel[m_str] = {
                        "user_id": m_str,
                        "channel_id": cid,
                        "self_mute": False,
                        "self_deaf": False,
                        "self_stream": False,
                        "self_video": False,
                        "mute": False,
                        "deaf": False,
                        "suppress": False,
                        "request_to_speak": False,
                        "joined_at": now,
                    }
        if cid and users_in_channel:
            channel_counts[cid] = max(channel_counts.get(cid, 0), len(users_in_channel))
            if self.viewer_engine and self.viewer_engine.user_id and (self.viewer_engine.voice_ready or self.viewer_engine.stream_watching_media):
                vid = str(self.viewer_engine.user_id)
                if vid not in users_in_channel:
                    users_in_channel[vid] = {
                        "user_id": vid,
                        "channel_id": cid,
                        "self_mute": True,
                        "self_deaf": False,
                        "self_stream": False,
                        "self_video": False,
                        "mute": False,
                        "deaf": False,
                        "suppress": False,
                        "request_to_speak": False,
                        "joined_at": now,
                    }
        if cid and users_in_channel:
            channel_counts[cid] = max(channel_counts.get(cid, 0), len(users_in_channel))
        user_rows: list[dict[str, Any]] = []
        for uid, vst in users_in_channel.items():
            prof = profiles.get(uid) or {}
            pres = presences.get(uid) or {}
            is_self = bool(self.user_id and uid == str(self.user_id))
            is_viewer = bool(self.viewer_engine and self.viewer_engine.user_id and uid == str(self.viewer_engine.user_id))
            fallback_name = self.viewer_engine.username if is_viewer and self.viewer_engine and self.viewer_engine.username else f"User {uid[-4:]}"
            disp = prof.get("nick") or prof.get("global_name") or prof.get("username") or fallback_name
            user_rows.append({
                "id": uid,
                "display_name": disp,
                "username": prof.get("username") or fallback_name,
                "avatar_url": prof.get("avatar_url") or self._default_avatar_url(uid),
                "clan_tag": prof.get("clan_tag") or "",
                "clan_badge_url": prof.get("clan_badge_url") or "",
                "is_self": is_self,
                "is_alt_watcher": is_viewer,
                "self_mute": bool(vst.get("self_mute")),
                "self_deaf": bool(vst.get("self_deaf")),
                "self_stream": bool(vst.get("self_stream")),
                "self_video": bool(vst.get("self_video")),
                "mute": bool(vst.get("mute")),
                "deaf": bool(vst.get("deaf")),
                "suppress": bool(vst.get("suppress")),
                "request_to_speak": bool(vst.get("request_to_speak")),
                "status": pres.get("status") or "online",
                "activity_text": pres.get("activity_text") or "",
                "activities": pres.get("activities") or [],
            })
        user_rows.sort(key=lambda r: (not r["self_stream"], not r["is_self"], r["display_name"].lower()))
        elapsed_vc = max(0.0, now - self.voice_joined_at) if (self.voice_connected and self.voice_joined_at > 0) else 0.0
        return {
            "guild_id": gid,
            "channel_id": cid,
            "channel_counts": channel_counts,
            "channel_users": user_rows,
            "voice_joined_at": self.voice_joined_at,
            "voice_elapsed_seconds": round(elapsed_vc, 1),
        }

    def get_viewer_count(self) -> int:
        members = set(self.channel_members) | set(self.stream_viewer_ids)
        if self.user_id:
            members.discard(str(self.user_id))
        if self.viewer_engine and self.viewer_engine.running:
            if self.viewer_engine.user_id:
                members.add(str(self.viewer_engine.user_id))
            else:
                return max(len(members), 1)
        return len(members)

    def _resolve_video_path(self) -> str | None:
        base_dir = os.path.dirname(os.path.abspath(__file__))
        for rel in ("assets/video.mp4", "assets/hero_arena.mp4"):
            for root in (str(ROOT), base_dir, "."):
                candidate = os.path.join(root, rel)
                if os.path.exists(candidate):
                    return candidate
        return None

    def _send_gateway_identify(self) -> None:
        if not self.ws or self.ws.closed:
            return
        self.ws.send(json.dumps({
            "op": 2,
            "d": {
                "token": self.state.token,
                "capabilities": 16381,
                "properties": self.session.props_dict,
                "presence": {
                    "status": "online",
                    "since": 0,
                    "activities": [],
                    "afk": False,
                },
                "compress": False,
                "client_state": {"guild_versions": {}},
            },
        }))

    def _send_client_init(self) -> None:
        if not self.ws or self.ws.closed:
            return
        try:
            self.ws.send(json.dumps({
                "op": 41,
                "d": {
                    "initialization_timestamp": int(time.time() * 1000),
                    "session_id": self.session.heartbeat_session,
                    "client_launch_id": self.session.props_dict.get("client_launch_id", self.session.launch_signature),
                },
            }))
        except Exception:
            pass

    def _send_voice_state(self, channel_id: str | None, guild_id: str | None = None) -> None:
        if not self.ws or self.ws.closed:
            return
        target_guild = guild_id or self.guild_id
        if not target_guild:
            return
        self.ws.send(json.dumps({
            "op": 4,
            "d": {
                "guild_id": target_guild,
                "channel_id": channel_id,
                "self_mute": False,
                "self_deaf": False,
                "self_video": False,
                "flags": 2,
            },
        }))

    def _lookup_guild_tier(self, guild_id: str) -> None:
        if not guild_id:
            return
        for g in self._cached_supplemental_guilds:
            if str(g.get("id")) == str(guild_id) and g.get("premium_tier") is not None:
                self.guild_premium_tier = int(g.get("premium_tier") or 0)
                return
        try:
            status, data = _discord_api_get(
                f"https://discord.com/api/v9/guilds/{guild_id}?with_counts=false",
                self.state.token,
                self.session.super_props,
            )
            if status == 200 and isinstance(data, dict) and data.get("premium_tier") is not None:
                self.guild_premium_tier = int(data.get("premium_tier") or 0)
        except Exception:
            pass

    def _build_science_ctx(self) -> dict | None:
        if not self.voice_conn or not self.stream_conn:
            return None
        v_host = _host_of(self.voice_endpoint)
        s_host = _host_of(self.stream_endpoint)
        v_msid = self.voice_conn.media_session_id or str(uuid.uuid4())
        s_msid = self.stream_conn.media_session_id or str(uuid.uuid4())
        v_rtc = self.voice_conn.rtc_connection_id or str(uuid.uuid4())
        s_rtc = self.stream_conn.rtc_connection_id or str(uuid.uuid4())
        return {
            "guild_id": self.guild_id,
            "channel_id": self.channel_id,
            "user_id": self.user_id,
            "voice_host": v_host,
            "stream_host": s_host,
            "voice_msid": v_msid,
            "stream_msid": s_msid,
            "vrtc": v_rtc,
            "srtc": s_rtc,
            "voice_states": max(1, len(self.channel_members) + 1),
            "guild_tier": self.guild_premium_tier,
            "stream_region": self.stream_region or _region_of(s_host) or _region_of(v_host),
            "sfu_address": self.stream_conn.voice_ip or None,
        }

    def _try_start_science(self) -> None:
        C = self.console
        with self._cycle_lock:
            if not self.running or not self.stream_connected:
                return
            if not self.stream_conn or self.stream_conn.closed:
                return
            if self._science_ctx is None:
                ctx = self._build_science_ctx()
                if not ctx:
                    return
                self._science_ctx = ctx
                now = time.time()
                self.cycle_started_at = now
                self._science_started_at = now
                self.cycle_ended_sent = False
                self._dave_sent = False
                self._dave_due_at = now + 9.5
                self.cycle_max_viewers = self.get_viewer_count()
                self.zero_recv_sec = 0.0
            ctx_copy = dict(self._science_ctx)

        events = self.science.build_started_events(ctx_copy)
        ok, status = self.science.post(events)
        self.science_ok = ok
        self.science_status = status
        if ok:
            C.ok("science", "Go Live start telemetry accepted (204) — server hour tracking active")
        else:
            C.warn("science", f"Go Live telemetry returned status={status or 'network_err'} — retrying every 30s")
            if status in (401, 403):
                self.science.refresh_user_premium()
                _refresh_cookie_preserving_clearance(self.state)
            self._science_retry_at = time.time() + 30.0

    def _end_science_cycle(self) -> None:
        with self._cycle_lock:
            self._preview_stop.set()
            ctx = self._science_ctx
            already_sent = self.cycle_ended_sent
            started_at = self.cycle_started_at
            max_v = max(self.cycle_max_viewers, self.get_viewer_count())
            zero_sec = int(round(self.zero_recv_sec))
            if ctx and not already_sent and started_at > 0:
                self.cycle_ended_sent = True
            else:
                ctx = None
            self._science_ctx = None
            self.science_ok = False
            self._dave_sent = False
        if ctx:
            dur = max(1.0, time.time() - started_at)
            ok = self.science.send_stream_ended(ctx, dur, max_v, zero_sec)
            if ok:
                self.console.ok("science", f"Go Live cycle flushed cleanly (video_stream_ended, {dur / 3600.0:.2f}h)")
            else:
                self.console.warn("science", f"video_stream_ended queued/failed (status={self.science.last_status})")

    def _start_preview_loop(self, stream_key: str) -> None:
        self._preview_stop.set()
        self._preview_stop = threading.Event()
        stop_ev = self._preview_stop
        video_path = self._resolve_video_path()
        self._preview_thread = threading.Thread(
            target=_upload_preview_loop,
            args=(
                self.state.token,
                self.session.super_props,
                stream_key,
                video_path,
                lambda: self.running and self.stream_connected and not stop_ev.is_set(),
                self.console,
                self.state.cookie,
                getattr(self, "_on_preview_frame", None),
            ),
            daemon=True,
        )
        self._preview_thread.start()

    def _rollover_10h_cycle(self) -> None:
        if self._rolling_over or not self.running:
            return
        self._rolling_over = True
        try:
            self.console.info("stream", "10h telemetry cycle reached — flushing video_stream_ended and starting fresh cycle...")
            self._end_science_cycle()
            self.stream_connected = False
            if self.ws and not self.ws.closed and self.stream_key:
                try:
                    self.ws.send(json.dumps({"op": 19, "d": {"stream_key": self.stream_key}}))
                except Exception:
                    pass
            if self.stream_conn:
                try:
                    self.stream_conn.close()
                except Exception:
                    pass
                self.stream_conn = None
            time.sleep(2.5)
            if self.running and self.ws and not self.ws.closed and self.voice_connected and not self._user_left_vc:
                self.ws.send(json.dumps({
                    "op": 18,
                    "d": {
                        "type": "guild",
                        "guild_id": self.guild_id,
                        "channel_id": self.channel_id,
                        "preferred_region": None,
                    },
                }))
        except Exception:
            pass
        finally:
            self._rolling_over = False

    def _stream_ticker(self) -> None:
        self.last_tick_time = time.time()
        while self.running:
            time.sleep(1.0)
            if not self.running:
                break
            now = time.time()
            dt = now - self.last_tick_time
            self.last_tick_time = now
            viewers = self.get_viewer_count()
            if self.stream_connected:
                self.cycle_max_viewers = max(self.cycle_max_viewers, viewers)
                if viewers > 0:
                    if self.science_ok:
                        self.counted_stream_seconds += dt
                else:
                    self.zero_recv_sec += dt
                if self.cycle_started_at > 0 and not self.cycle_ended_sent and (now - self.cycle_started_at) >= MAX_CYCLE_SECONDS:
                    threading.Thread(target=self._rollover_10h_cycle, daemon=True).start()

    def _lookup_channel_name(self, channel_id: str) -> tuple[str, str]:
        try:
            status, data = _discord_api_get(f"https://discord.com/api/v9/channels/{channel_id}", self.state.token, self.session.super_props)
            if status == 200 and isinstance(data, dict):
                name = str(data.get("name", "channel"))
                guild_id = str(data.get("guild_id", ""))
                return name, guild_id
        except Exception:
            pass
        return "channel", ""

    def start_stream(self, guild_id: str = "", channel_id: str = "") -> None:
        C = self.console
        C.rule()
        C.info(f"{C.MAGENTA}Headless Gateway Live Streamer{C.WHITE}")
        C.rule()
        C.info("connecting to discord gateway (wss://gateway.discord.gg)...")

        self.ws = MiniWebSocket(GATEWAY_URL, path="/?v=9&encoding=json")
        try:
            self.ws.connect()
        except Exception as exc:
            C.err("gateway", f"connection failed: {exc}")
            C.rule()
            input(f"  {C.ORANGE}›{C.RESET} press enter to return to menu")
            return

        C.ok("gateway", "connected")
        self.running = True
        self.start_time = time.time()
        self.counted_stream_seconds = 0.0
        self.user_id = _user_id_from_token(self.state.token) or ""
        self.stream_ever_active = False
        self._stream_recreate_attempts = 0
        self._user_left_vc = False
        self._was_already_in_vc = False
        self.ready_received.clear()

        event_thread = threading.Thread(
            target=self._event_loop,
            daemon=True,
        )
        event_thread.start()

        self.ready_received.wait(timeout=5.0)

        if not self.running:
            C.rule()
            input(f"  {C.ORANGE}›{C.RESET} press enter to return to menu")
            return

        if self.detected_channel_id:
            self._was_already_in_vc = True
            target_channel_id = self.detected_channel_id
            target_guild_id = self.detected_guild_id
            ch_name, api_gid = self._lookup_channel_name(target_channel_id)
            if not target_guild_id and api_gid:
                target_guild_id = api_gid
            self.channel_name = ch_name
            C.ok("voice", f"voice channel connection detected: {C.WHITE}#{ch_name}{C.RESET} ({target_channel_id})")
            C.info(f"{C.GREY}starting streaming there and next procedures...{C.RESET}")
        else:
            C.info("no active voice channel detected on discord client.")
            target_guild_id = ""
            target_channel_id = ""
            while True:
                default_cid = self.state.last_channel_id
                prompt_str = f"  {C.GREY}voice channel id (or link)" + (f" [default: {default_cid}]:{C.RESET} " if default_cid else f":{C.RESET} ")
                raw_in = input(prompt_str).strip()
                if not raw_in and default_cid:
                    raw_in = default_cid
                if not raw_in:
                    C.err("input", "voice channel id is required")
                    self._cleanup(self.guild_id)
                    return
                if raw_in.lower() in ("q", "quit", "exit"):
                    self._cleanup(self.guild_id)
                    return

                cid = extract_channel_id(raw_in)
                valid, gid, name = validate_stream_target(
                    token=self.state.token,
                    super_props=self.session.super_props,
                    channel_id=cid,
                    console=C,
                )
                if valid:
                    target_channel_id = cid
                    target_guild_id = gid
                    self.channel_name = name
                    self.state.last_guild_id = gid
                    self.state.last_channel_id = cid
                    self.state.save()
                    break

                retry = input(f"  {C.ORANGE}›{C.RESET} try entering channel ID again? (y/n, default: y): ").strip().lower()
                if retry in ("n", "no", "q", "exit"):
                    self._cleanup(self.guild_id)
                    return

        self.guild_id = target_guild_id
        self.channel_id = target_channel_id
        self._lookup_guild_tier(self.guild_id)
        self.science.refresh_user_premium()
        _check_discord_consent(self.state.token, self.session.super_props, C)
        self._badge_start_hours = _read_streaming_badge_progress(self.state.token, self.session.super_props)
        self._badge_last_poll = time.time()
        if self._badge_start_hours is not None:
            C.ok("badge", f"Discord Streaming badge baseline: {C.CYAN}{self._badge_start_hours:.2f}h{C.RESET}")

        for g in self._cached_supplemental_guilds:
            if str(g.get("id")) == str(self.guild_id):
                for vs in g.get("voice_states", []):
                    if str(vs.get("channel_id")) == str(self.channel_id):
                        u = str(vs.get("user_id"))
                        if u != str(self.user_id):
                            self.channel_members.add(u)

        if self.state.has_viewer_token:
            C.info("viewer", "launching automated alt viewer account (with media+DAVE receiver)...")
            self.viewer_engine = ViewerEngine(self.state.viewer_token, C)
            self.viewer_engine.start(self.guild_id, self.channel_id)
        else:
            C.info("viewer", f"{C.GREY}no alt viewer token set · run Option 3 in main menu to automate stream viewing{C.RESET}")

        try:
            self._send_voice_state(self.channel_id)
            C.ok("voice", f"joining voice channel {C.ORANGE}#{self.channel_name}{C.RESET} ({self.channel_id})")
        except Exception as exc:
            C.err("voice", f"failed to join voice channel: {exc}")
            self._cleanup(self.guild_id)
            return

        self._ticker_thread = threading.Thread(
            target=self._stream_ticker,
            daemon=True,
        )
        self._ticker_thread.start()

        self._status_thread = threading.Thread(
            target=self._status_display,
            daemon=True,
        )
        self._status_thread.start()

        print()
        C.info(f"{C.GREY}press enter at any time to stop streaming...{C.RESET}")
        C.rule()
        try:
            import msvcrt
            while self.running:
                if msvcrt.kbhit():
                    ch = msvcrt.getch()
                    if ch in (b'\r', b'\n', b'\x03'):
                        break
                time.sleep(0.1)
        except Exception:
            while self.running:
                time.sleep(0.5)

        self._cleanup(self.guild_id)

    def _force_rejoin_voice(self) -> None:
        if not self.running or not self.ws or self.ws.closed or not self.channel_id:
            return
        self._end_science_cycle()
        self._rejoining_voice = True
        self.stream_connected = False
        self.voice_connected = False
        if self.stream_conn:
            try:
                self.stream_conn.close()
            except Exception:
                pass
            self.stream_conn = None
        if self.voice_conn:
            try:
                self.voice_conn.close()
            except Exception:
                pass
            self.voice_conn = None
        try:
            self._send_voice_state(None)
        except Exception:
            pass
        time.sleep(0.5)
        try:
            self._send_voice_state(self.channel_id)
            self.console.ok("voice", f"re-joining voice channel {self.console.ORANGE}#{self.channel_name}{self.console.RESET} ({self.channel_id})")
        except Exception:
            pass

    def _request_go_live(self, reset_first: bool = False) -> None:
        if not self.running or not self.ws or self.ws.closed or not self.voice_connected or self._user_left_vc:
            return
        if reset_first and self.stream_key:
            try:
                self.ws.send(json.dumps({"op": 19, "d": {"stream_key": self.stream_key}}))
                time.sleep(0.5)
            except Exception:
                pass
        self._stream_create_ev.clear()
        try:
            self.ws.send(json.dumps({
                "op": 18,
                "d": {
                    "type": "guild",
                    "guild_id": self.guild_id,
                    "channel_id": self.channel_id,
                    "preferred_region": None,
                },
            }))
        except Exception as exc:
            self.console.warn("stream", f"stream create send error: {exc}")

    def _status_display(self) -> None:
        disconnected_ticks = 0
        while self.running:
            time.sleep(10)
            if not self.running:
                break
            if self.voice_conn and (getattr(self.voice_conn, "closed", False) or not self.voice_conn.running or not self.voice_conn.ws or self.voice_conn.ws.closed):
                self.voice_connected = False
            stream_rtc_alive = bool(
                self.stream_conn
                and not getattr(self.stream_conn, "closed", False)
                and self.stream_conn.running
                and self.stream_conn.media_session_id
                and self.stream_conn.ws
                and not self.stream_conn.ws.closed
            )
            if self.stream_conn and not self._stream_connecting and not stream_rtc_alive:
                self.stream_connected = False

            now = time.time()
            self.science.flush_outbox()

            if self.stream_connected and self.stream_conn and not self.stream_conn.closed:
                if not self.science_ok and now >= self._science_retry_at:
                    self._try_start_science()
                if self._science_ctx and not self._dave_sent and now >= self._dave_due_at:
                    roster = max(1, self.get_viewer_count() + 1)
                    since_ms = max(1000, int((now - self._science_started_at) * 1000))
                    self.science.send_dave_transition(self._science_ctx, roster, since_ms)
                    self._dave_sent = True

            if (now - self._badge_last_poll) >= 3600:
                self._badge_last_poll = now
                cur_hours = _read_streaming_badge_progress(self.state.token, self.session.super_props)
                if cur_hours is not None:
                    delta = f" (+{cur_hours - self._badge_start_hours:.2f}h this run)" if self._badge_start_hours is not None else ""
                    self.console.ok("badge", f"Discord Streaming badge progress: {self.console.CYAN}{cur_hours:.2f}h{self.console.RESET}{delta}")

            counted_hours = self.counted_stream_seconds / 3600.0
            timer_str = format_timer(self.counted_stream_seconds)
            viewers = self.get_viewer_count()
            alt_media = bool(self.viewer_engine and self.viewer_engine.stream_watching_media)
            sfu_demand = bool(self.stream_conn and (self.stream_conn.viewer_pixel_demand > 0 or self.stream_conn.pixel_demand_any))
            rx_tag = " · rx=live" if (alt_media or sfu_demand) else ""
            if stream_rtc_alive:
                self._stream_stalled_ticks = 0
            if self.stream_connected and stream_rtc_alive:
                disconnected_ticks = 0
                if viewers > 0 and self.science_ok:
                    lbl = f"{viewers} viewer" if viewers == 1 else f"{viewers} viewers"
                    status = f"{self.console.MAGENTA}🔴 LIVE ({lbl}{rx_tag}){self.console.RESET}"
                    self.console.live("stream", f"{status} · {timer_str} ({counted_hours:.2f}h) counted")
                elif viewers > 0:
                    status = f"{self.console.YELLOW}⚠️ LIVE (science {self.science_status or 'pending'}: retrying){self.console.RESET}"
                    self.console.live("stream", f"{status} · {timer_str} ({counted_hours:.2f}h) counted")
                else:
                    status = f"{self.console.YELLOW}⚠️ LIVE (0 VIEWERS: PAUSED){self.console.RESET}"
                    self.console.live("stream", f"{status} · {timer_str} ({counted_hours:.2f}h) counted {self.console.GREY}(accumulation paused - waiting for viewer){self.console.RESET}")
            elif self.voice_connected:
                disconnected_ticks = 0
                status = f"{self.console.CYAN}⏳ starting stream{self.console.RESET}"
                self.console.live("stream", f"{status} · {timer_str} ({counted_hours:.2f}h) counted")
                if not self._stream_connecting:
                    self._stream_stalled_ticks += 1
                    if self._stream_stalled_ticks >= 2 and not self._user_left_vc:
                        self._stream_stalled_ticks = 0
                        self.console.warn("stream", "Stream RTC v8 stalled/pending — re-requesting Go Live (op 18)...")
                        threading.Thread(target=self._request_go_live, args=(True,), daemon=True).start()
            else:
                disconnected_ticks += 1
                status = f"{self.console.YELLOW}⏳ reconnecting{self.console.RESET}"
                self.console.live("stream", f"{status} · {timer_str} ({counted_hours:.2f}h) counted")
                if disconnected_ticks >= 2 and not self._user_left_vc:
                    self.console.warn("watchdog", "voice/stream connection stalled — triggering auto-recovery...")
                    self._force_rejoin_voice()
                    disconnected_ticks = 0

            if self.stream_connected and self.stream_key and self.ws and not self.ws.closed:
                try:
                    self.ws.send(json.dumps({
                        "op": 22,
                        "d": {
                            "stream_key": self.stream_key,
                            "paused": False,
                        },
                    }))
                except Exception:
                    pass
                if self.viewer_engine:
                    self.viewer_engine.watch(self.stream_key)

    def _reconnect(self, can_resume: bool = True) -> bool:
        C = self.console
        self._end_science_cycle()
        self.stream_connected = False
        self.voice_connected = False

        if self.stream_conn:
            try:
                self.stream_conn.close()
            except Exception:
                pass
            self.stream_conn = None

        if self.voice_conn:
            try:
                self.voice_conn.close()
            except Exception:
                pass
            self.voice_conn = None

        if self.ws:
            try:
                self.ws.close()
            except Exception:
                pass
            self.ws = None

        attempts = 0
        backoff = 3
        while self.running:
            attempts += 1
            C.warn("gateway", f"reconnecting to gateway in {backoff}s (attempt {attempts})...")
            for _ in range(backoff * 10):
                if not self.running:
                    return False
                time.sleep(0.1)

            try:
                self.ws = MiniWebSocket(GATEWAY_URL, path="/?v=9&encoding=json")
                self.ws.connect()

                hello_msg = None
                for _ in range(15):
                    m = self.ws.recv(timeout=1.0)
                    if isinstance(m, dict) and m.get("op") == "close":
                        code = m.get("code")
                        reason = m.get("reason", "")
                        if code == 4004:
                            C.err("auth", "fatal gateway authentication failure (code 4004: invalid token)")
                            C.err("auth", "please use Option 4 or 5 in the menu to update your token.")
                            self.running = False
                            return False
                    if m and m.get("op") == 10:
                        hello_msg = m
                        break
                    time.sleep(0.1)

                if not hello_msg:
                    C.warn("gateway", "did not receive hello from gateway, retrying...")
                    self.ws.close()
                    self.ws = None
                    backoff = min(15, backoff + 2)
                    continue

                d_hello = hello_msg.get("d", {})
                self.heartbeat_interval = d_hello.get("heartbeat_interval", 41250) / 1000.0

                self.ws.send(json.dumps({"op": 1, "d": self.sequence}))

                resumed = False
                if can_resume and self.gateway_session_id and self.sequence is not None:
                    C.info("attempting to resume gateway session (op 6)...")
                    try:
                        self.ws.send(json.dumps({
                            "op": 6,
                            "d": {
                                "token": self.state.token,
                                "session_id": self.gateway_session_id,
                                "seq": self.sequence,
                            },
                        }))

                        for _ in range(30):
                            res_msg = self.ws.recv(timeout=1.0)
                            if isinstance(res_msg, dict):
                                if res_msg.get("op") == "close":
                                    code = res_msg.get("code")
                                    if code == 4004:
                                        C.err("auth", "fatal gateway authentication failure (code 4004: invalid token)")
                                        C.err("auth", "please use Option 4 or 5 in the menu to update your token.")
                                        self.running = False
                                        return False
                                op_res = res_msg.get("op")
                                t_res = res_msg.get("t")
                                if op_res == 0 and t_res == "RESUMED":
                                    C.ok("gateway", "session resumed successfully")
                                    resumed = True
                                    break
                                elif op_res == 9:
                                    C.warn("gateway", "resume failed (invalid session), falling back to identify")
                                    time.sleep(1.0)
                                    break
                                elif op_res == 0 and t_res == "READY":
                                    self._handle_dispatch("READY", res_msg.get("d", {}))
                                    resumed = True
                                    break
                            time.sleep(0.1)
                    except Exception:
                        resumed = False

                if not resumed:
                    C.info("sending identify (op 2)...")
                    self._send_gateway_identify()

                    for _ in range(30):
                        test_msg = self.ws.recv(timeout=1.0)
                        if isinstance(test_msg, dict):
                            if test_msg.get("op") == "close":
                                code = test_msg.get("code")
                                if code == 4004:
                                    C.err("auth", "fatal gateway authentication failure (code 4004: invalid token)")
                                    C.err("auth", "please use Option 4 or 5 in the menu to update your token.")
                                    self.running = False
                                    return False
                            elif test_msg.get("op") == 0 and test_msg.get("t") == "READY":
                                self._handle_dispatch("READY", test_msg.get("d", {}))
                                resumed = True
                                break
                        time.sleep(0.1)

                if not resumed:
                    C.warn("gateway", "gateway connected but READY not received, retrying...")
                    if self.ws:
                        self.ws.close()
                        self.ws = None
                    backoff = min(15, backoff + 2)
                    continue

                if self.channel_id:
                    self._force_rejoin_voice()

                C.ok("gateway", "gateway reconnected successfully")
                return True

            except Exception as exc:
                C.warn("gateway", f"reconnect attempt {attempts} failed: {exc}")
                if self.ws:
                    self.ws.close()
                    self.ws = None
                backoff = min(15, backoff + 2)

        return False

    def _event_loop(self) -> None:
        last_hb = time.time()

        while self.running:
            try:
                if not self.ws or self.ws.closed:
                    if not self._reconnect():
                        break
                    last_hb = time.time()
                    continue

                now = time.time()

                if now - last_hb > self.heartbeat_interval:
                    if self.ws and not self.ws.closed:
                        try:
                            self.ws.send(json.dumps({"op": 1, "d": self.sequence}))
                            last_hb = now
                        except Exception as exc:
                            self.console.warn("gateway", f"heartbeat failed ({exc})")
                            if not self._reconnect():
                                break
                            last_hb = time.time()
                            continue

                msg = self.ws.recv(timeout=1.0)
                if not msg:
                    continue

                if isinstance(msg, dict) and msg.get("op") == "close":
                    code = msg.get("code")
                    reason = msg.get("reason", "")
                    self.console.warn("gateway", f"gateway closed connection (code {code}: {reason})")
                    if code == 4004:
                        self.console.err("auth", "fatal: gateway authentication failed (code 4004: invalid token)")
                        self.console.err("auth", "please use Option 4 or 5 in the menu to update your token.")
                        self.running = False
                        break
                    elif code in (4010, 4011, 4012, 4013, 4014):
                        self.console.err("gateway", f"fatal gateway error (code {code}: {reason}) — stopping.")
                        self.running = False
                        break

                    if not self._reconnect():
                        break
                    last_hb = time.time()
                    continue

                op = msg.get("op")
                seq = msg.get("s")
                t = msg.get("t")
                d = msg.get("d") or {}

                if seq is not None:
                    self.sequence = seq

                if op == 10:
                    self.heartbeat_interval = d.get("heartbeat_interval", 41250) / 1000.0
                    last_hb = time.time()

                    self.ws.send(json.dumps({"op": 1, "d": self.sequence}))
                    self._send_gateway_identify()

                elif op == 1:
                    self.ws.send(json.dumps({"op": 1, "d": self.sequence}))
                    last_hb = now

                elif op == 11:
                    pass

                elif op == 0:
                    if t == "RESUMED":
                        self.console.ok("gateway", "gateway session resumed successfully")
                        if self.channel_id:
                            self._force_rejoin_voice()
                    else:
                        self._handle_dispatch(t, d)

                elif op == 7:
                    self.console.warn("gateway", "discord requested gateway reconnect (op 7)")
                    if not self._reconnect(can_resume=True):
                        break
                    last_hb = time.time()

                elif op == 9:
                    resumable = bool(d)
                    self.console.warn("gateway", f"session invalidated (op 9, resumable={resumable})")
                    if not self._reconnect(can_resume=resumable):
                        break
                    last_hb = time.time()

            except Exception as exc:
                if not self.running:
                    break
                self.console.warn("gateway", f"connection dropped: {exc}")
                if not self._reconnect():
                    break
                last_hb = time.time()

    def _handle_dispatch(self, event_type: str, d: dict) -> None:
        C = self.console

        if event_type == "READY":
            self.gateway_session_id = d.get("session_id", "")
            user_data = d.get("user", {})
            username = user_data.get("username", "?")
            self.user_id = str(user_data.get("id", self.user_id))
            self._ingest_user_obj(user_data)
            for uo in (d.get("users") or []):
                self._ingest_user_obj(uo)
            guilds_raw = d.get("guilds") or []
            merged_members = d.get("merged_members") or []
            merged_presences = d.get("merged_presences") or {}
            mp_guilds = merged_presences.get("guilds") if isinstance(merged_presences, dict) else []
            for idx, g in enumerate(guilds_raw):
                if not isinstance(g, dict):
                    continue
                gid = str(g.get("id") or "")
                for mo in (g.get("members") or []):
                    if isinstance(mo, dict):
                        self._ingest_user_obj(mo.get("user"), mo, guild_id=gid)
                if idx < len(merged_members) and isinstance(merged_members[idx], list):
                    for mo in merged_members[idx]:
                        if isinstance(mo, dict):
                            self._ingest_user_obj(mo.get("user") or {"id": mo.get("user_id")}, mo, guild_id=gid)
                for pr in (g.get("presences") or []):
                    self._ingest_presence_obj(pr)
                if isinstance(mp_guilds, list) and idx < len(mp_guilds) and isinstance(mp_guilds[idx], list):
                    for pr in mp_guilds[idx]:
                        self._ingest_presence_obj(pr)
                for vs in (g.get("voice_states") or []):
                    if gid:
                        self._ingest_voice_state(gid, vs)
            if isinstance(merged_presences, dict):
                for pr in (merged_presences.get("friends") or []):
                    self._ingest_presence_obj(pr)
            C.ok("auth", f"gateway authenticated ({username})")
            self._send_client_init()

        elif event_type == "READY_SUPPLEMENTAL":
            guilds = d.get("guilds", [])
            self._cached_supplemental_guilds = guilds
            merged_members = d.get("merged_members") or []
            merged_presences = d.get("merged_presences") or {}
            mp_guilds = merged_presences.get("guilds") if isinstance(merged_presences, dict) else []
            for idx, g in enumerate(guilds):
                gid = str(g.get("id"))
                if idx < len(merged_members) and isinstance(merged_members[idx], list):
                    for mo in merged_members[idx]:
                        if isinstance(mo, dict):
                            self._ingest_user_obj(mo.get("user") or {"id": mo.get("user_id")}, mo, guild_id=gid)
                if isinstance(mp_guilds, list) and idx < len(mp_guilds) and isinstance(mp_guilds[idx], list):
                    for pr in mp_guilds[idx]:
                        self._ingest_presence_obj(pr)
                vstates = g.get("voice_states", [])
                for vs in vstates:
                    self._ingest_voice_state(gid, vs)
                    vs_uid = str(vs.get("user_id"))
                    vs_cid = str(vs.get("channel_id") or "")
                    if vs_uid == str(self.user_id) and vs_cid:
                        self.detected_guild_id = gid
                        self.detected_channel_id = vs_cid
                        if vs.get("session_id"):
                            self.voice_session_id = vs.get("session_id")
                    elif self.channel_id and vs_cid == str(self.channel_id) and vs_uid != str(self.user_id):
                        self.channel_members.add(vs_uid)
            self.ready_received.set()
            self._on_vc_state_changed()

        elif event_type == "GUILD_CREATE" or event_type == "PASSIVE_UPDATE_V1" or event_type == "PASSIVE_UPDATE_V2":
            gid = str(d.get("id") or d.get("guild_id") or "")
            for mo in (d.get("members") or []):
                if isinstance(mo, dict):
                    self._ingest_user_obj(mo.get("user"), mo, guild_id=gid)
            for pr in (d.get("presences") or []):
                self._ingest_presence_obj(pr)
            for vs in (d.get("voice_states") or []):
                if gid:
                    self._ingest_voice_state(gid, vs)
            self._on_vc_state_changed()

        elif event_type == "PRESENCE_UPDATE":
            self._ingest_presence_obj(d)
            uid = str(((d.get("user") or {}) if isinstance(d.get("user"), dict) else {}).get("id") or "")
            with self._vc_lock:
                in_active = (
                    str((self.voice_states_by_guild.get(self.guild_id) or {}).get(uid, {}).get("channel_id") or "") == str(self.channel_id)
                ) if (uid and self.guild_id and self.channel_id) else False
            if in_active:
                self._on_vc_state_changed()

        elif event_type == "GUILD_MEMBERS_CHUNK":
            gid = str(d.get("guild_id") or "")
            for mo in (d.get("members") or []):
                if isinstance(mo, dict):
                    self._ingest_user_obj(mo.get("user"), mo, guild_id=gid)
            for pr in (d.get("presences") or []):
                self._ingest_presence_obj(pr)
            self._on_vc_state_changed()

        elif event_type == "VOICE_STATE_UPDATE":
            vs_user_id = str(d.get("user_id"))
            vs_channel_id = d.get("channel_id")
            vs_guild_id = str(d.get("guild_id") or "")
            if vs_guild_id:
                self._ingest_voice_state(vs_guild_id, d)

            if not self.detected_channel_id and not self.ready_received.is_set():
                if vs_user_id == str(self.user_id) and vs_channel_id:
                    self.detected_channel_id = str(vs_channel_id)
                    self.detected_guild_id = vs_guild_id

            if vs_user_id == str(self.user_id):
                new_session = d.get("session_id", "")
                if new_session:
                    self.voice_session_id = new_session

                if vs_channel_id and str(vs_channel_id) == str(self.channel_id):
                    self._rejoining_voice = False
                    if self.voice_joined_at <= 0.0:
                        self.voice_joined_at = time.time()

                if (self.voice_connected or self.stream_connected or self.stream_ever_active):
                    if vs_channel_id is None:
                        if self._rejoining_voice:
                            return
                        if not self.voice_conn or self.voice_conn.ws is None or self.voice_conn.ws.closed:
                            C.warn("voice", "user manually disconnected from voice channel in Discord app")
                            C.info("gracefully stopping stream engine and saving accumulated stream hours...")
                            self._user_left_vc = True
                            self.voice_connected = False
                            self.stream_connected = False
                            self.voice_joined_at = 0.0
                            self.running = False
                            return

                    elif self.channel_id and str(vs_channel_id) != str(self.channel_id):
                        if not self.voice_conn or self.voice_conn.ws is None or self.voice_conn.ws.closed:
                            C.warn("voice", f"user moved to another voice channel ({vs_channel_id}) in Discord app")
                            C.info("stopping stream on old channel and saving accumulated stream hours...")
                            self._user_left_vc = True
                            self.voice_connected = False
                            self.stream_connected = False
                            self.voice_joined_at = 0.0
                            self.running = False
                            return

                C.ok("voice", f"voice state updated (session: {self.voice_session_id[:8]}...)")
                self._on_vc_state_changed()
            else:
                if self.channel_id:
                    if vs_channel_id and str(vs_channel_id) == str(self.channel_id):
                        was_zero = (self.get_viewer_count() == 0)
                        self.channel_members.add(vs_user_id)
                        if self.voice_conn:
                            self.voice_conn.connected_users.add(vs_user_id)
                        if self.stream_conn:
                            self.stream_conn.connected_users.add(vs_user_id)
                        if self.viewer_engine:
                            self.viewer_engine.known_users.add(vs_user_id)
                        if was_zero and self.stream_connected:
                            C.ok("viewer", f"viewer joined voice channel ({len(self.channel_members)} member(s) present) — stream hour accumulation RESUMED!")
                        threading.Thread(target=self.request_vc_sync, args=(vs_guild_id or self.guild_id, self.channel_id), daemon=True).start()
                    else:
                        if vs_user_id in self.channel_members:
                            self.channel_members.discard(vs_user_id)
                            if self.get_viewer_count() == 0 and self.stream_connected:
                                C.warn("viewer", "⚠️  all viewers left voice channel (0 present) — stream hour accumulation PAUSED!")
                    self._on_vc_state_changed()

        elif event_type == "VOICE_SERVER_UPDATE":
            self._rejoining_voice = False
            token = d.get("token", "")
            endpoint = d.get("endpoint") or ""
            v_guild = d.get("guild_id", self.guild_id)

            if not endpoint or not token:
                C.err("voice", "empty voice server endpoint/token")
                return

            if self.voice_connected or self.voice_conn:
                if self.voice_connected:
                    C.warn("voice", "voice server update received, re-establishing voice connection...")
                if self.voice_conn:
                    self.voice_conn.close()
                self.voice_connected = False

            self.voice_token = token
            self.voice_endpoint = endpoint
            C.ok("voice", f"voice server: {endpoint}")

            session_id = self.voice_session_id or self.gateway_session_id
            v_conn = VoiceConnection(
                endpoint=self.voice_endpoint,
                server_id=v_guild,
                user_id=self.user_id,
                session_id=session_id,
                token=self.voice_token,
                console=C,
                label="voice",
                is_stream=False,
                channel_id=self.channel_id,
                group_id=self.channel_id,
                known_users={self.user_id} | set(self.channel_members),
            )
            self.voice_conn = v_conn

            def _setup_voice_and_go_live() -> None:
                C.info("voice", "performing voice WebSocket handshake...")
                if v_conn.connect():
                    if self.voice_conn is not v_conn or not self.running:
                        v_conn.close()
                        return
                    v_conn.start_heartbeat()
                    v_conn.send_speaking(False)
                    v_conn.start_silence_pump()
                    self.voice_connected = True
                    C.ok("voice", f"{C.GREEN}voice connection established (ssrc={v_conn.ssrc}){C.RESET}")
                    self._on_vc_state_changed()
                    time.sleep(0.5)
                    C.info("stream", "requesting Go Live stream (op 18 Stream Create)...")
                    self._request_go_live(reset_first=False)
                else:
                    C.err("voice", "voice WebSocket handshake FAILED, requesting fresh voice session in 2s...")
                    time.sleep(2.0)
                    if self.running and not self.voice_connected:
                        self._force_rejoin_voice()

            threading.Thread(target=_setup_voice_and_go_live, daemon=True).start()

        elif event_type == "STREAM_CREATE":
            self.stream_key = d.get("stream_key", "")
            self.rtc_server_id = str(d.get("rtc_server_id") or "")
            self.rtc_channel_id = str(d.get("rtc_channel_id") or "")
            self.stream_region = str(d.get("region") or "")
            self._stream_create_ev.set()
            C.ok("stream", f"Go Live created! stream_key: {C.CYAN}{self.stream_key}{C.RESET}")
            self.stream_connected = True
            self.stream_ever_active = True
            self._stream_recreate_attempts = 0
            parts = str(self.stream_key).split(":")
            if len(parts) >= 4 and parts[0] == "guild":
                with self._vc_lock:
                    gmap = self.voice_states_by_guild.get(parts[1]) or {}
                    if parts[3] in gmap:
                        gmap[parts[3]]["self_stream"] = True

            viewer_ids = d.get("viewer_ids")
            if viewer_ids is not None:
                self.stream_viewer_ids = set(str(u) for u in viewer_ids if str(u) != str(self.user_id))
            self._on_vc_state_changed()

            if self.ws and not self.ws.closed and self.stream_key:
                try:
                    self.ws.send(json.dumps({
                        "op": 22,
                        "d": {
                            "stream_key": self.stream_key,
                            "paused": False,
                        },
                    }))
                    C.ok("stream", "stream marked unpaused (Opcode 22 STREAM_SET_PAUSED: paused=false)")
                except Exception:
                    pass
                self._start_preview_loop(self.stream_key)

            if self.viewer_engine and self.stream_key:
                skey_watch = self.stream_key
                def _fallback_watch() -> None:
                    time.sleep(3.5)
                    if self.running and self.viewer_engine and self.stream_key == skey_watch and not self.viewer_engine.stream_watching_media:
                        self.viewer_engine.watch(skey_watch)
                threading.Thread(target=_fallback_watch, daemon=True).start()

            print()
            C.rule()
            C.live("stream", f"{C.MAGENTA}● BROADCASTING LIVE{C.RESET}, discord shows your account as {C.MAGENTA}LIVE{C.RESET}")
            C.rule()
            print(f"  {C.YELLOW}⚠️  CRITICAL REQUIREMENTS FOR STREAM TIME TO ACCUMULATE:{C.RESET}")
            print(f"  {C.ORANGE}1.{C.RESET} {C.WHITE}An alt account (or friend) {C.YELLOW}MUST be in the voice channel{C.RESET}{C.WHITE} sitting or watching.{C.RESET}")
            print(f"     {C.GREY}› Discord will NOT count streaming hours if you stream alone in an empty channel!{C.RESET}")
            print(f"  {C.ORANGE}2.{C.RESET} {C.WHITE}Ensure {C.YELLOW}'Use data to personalize my Discord experience'{C.RESET}{C.WHITE} is turned {C.GREEN}ON{C.RESET}{C.WHITE}.{C.RESET}")
            print(f"     {C.GREY}› Check in Discord: User Settings (⚙) → Data & Privacy → Personalization.{C.RESET}")
            C.rule()
            if not HAS_CRYPTO:
                C.err("crypto", "cryptography package is missing — live video streaming will NOT work! Run: pip install -r requirements.txt")

            viewers = self.get_viewer_count()
            if viewers == 0:
                C.warn("viewer", "⚠️  NO VIEWERS DETECTED (0 in VC) - stream hour accumulation is PAUSED!")
                C.warn("viewer", "› Discord requires at least 1 other user in VC or watching stream to count hours.")
                C.info("viewer", f"{C.GREY}› Have an alt or friend join channel #{self.channel_name} or configure Option 3 (Alt Viewer).{C.RESET}")
            else:
                lbl = f"{viewers} viewer" if viewers == 1 else f"{viewers} viewers"
                C.ok("viewer", f"✓ {lbl} detected in voice channel - stream hour accumulation is ACTIVE")

        elif event_type == "STREAM_UPDATE":
            viewer_ids = d.get("viewer_ids")
            if viewer_ids is not None:
                self.stream_viewer_ids = set(str(u) for u in viewer_ids if str(u) != str(self.user_id))
            self._on_vc_state_changed()

        elif event_type == "STREAM_SERVER_UPDATE":
            token = d.get("token", "")
            endpoint = d.get("endpoint") or ""
            s_key = d.get("stream_key") or self.stream_key
            d_guild = str(d.get("guild_id") or "")
            if endpoint and token:
                self.stream_token = token
                self.stream_endpoint = endpoint
                C.ok("stream", f"stream media route: {endpoint}")
                if self.stream_conn:
                    self.stream_conn.close()
                    self.stream_conn = None
                self._stream_rtc_generation += 1
                gen = self._stream_rtc_generation

                def _connect_stream() -> None:
                    self._stream_connecting = True
                    try:
                        if not self.rtc_server_id:
                            self._stream_create_ev.wait(timeout=2.5)
                        if not self.running or gen != self._stream_rtc_generation:
                            return
                        eff_key = s_key or self.stream_key
                        rtc_sid = self.rtc_server_id or d_guild or self.guild_id or self.channel_id
                        v_sess = self.voice_session_id or self.gateway_session_id
                        gw_sess = self.gateway_session_id or v_sess
                        minus_one = str(int(rtc_sid) - 1) if str(rtc_sid).isdigit() else self.channel_id
                        ch_primary = self.rtc_channel_id or self.channel_id
                        grp_primary = self.rtc_channel_id or minus_one
                        known_stream_users = {self.user_id} | set(self.channel_members) | set(self.stream_viewer_ids)
                        if self.viewer_engine and self.viewer_engine.user_id:
                            known_stream_users.add(str(self.viewer_engine.user_id))

                        strategies = [
                            (str(rtc_sid), str(ch_primary), str(grp_primary), str(v_sess)),
                            (str(rtc_sid), str(self.channel_id), str(minus_one or self.channel_id), str(v_sess)),
                            (str(d_guild or self.guild_id or rtc_sid), str(ch_primary), str(grp_primary), str(gw_sess)),
                        ]
                        connected_conn: VoiceConnection | None = None
                        for idx, (srv_id, ch_id, grp_id, sess_id) in enumerate(strategies, start=1):
                            if not self.running or gen != self._stream_rtc_generation:
                                return
                            C.info("stream_rtc", f"connecting attempt {idx}/3 -> {endpoint} (srv={srv_id})")
                            cand = VoiceConnection(
                                endpoint=endpoint,
                                server_id=srv_id,
                                user_id=self.user_id,
                                session_id=sess_id,
                                token=token,
                                console=C,
                                label="stream_rtc",
                                is_stream=True,
                                stream_key=eff_key,
                                channel_id=ch_id,
                                group_id=grp_id,
                                known_users=known_stream_users,
                            )
                            self.stream_conn = cand
                            if cand.connect():
                                connected_conn = cand
                                break
                            cand.close()
                            if self.stream_conn is cand:
                                self.stream_conn = None
                            if idx < len(strategies) and self.running:
                                time.sleep(1.2)

                        if not connected_conn or not self.running or gen != self._stream_rtc_generation:
                            C.warn("stream_rtc", "all 3 stream media handshake attempts failed — re-requesting Go Live...")
                            self._stream_connecting = False
                            self._on_vc_state_changed()
                            if self.running and self.voice_connected and gen == self._stream_rtc_generation:
                                threading.Thread(target=self._request_go_live, args=(True,), daemon=True).start()
                            return

                        connected_conn.start_heartbeat()
                        try:
                            v_ssrc = connected_conn.video_ssrc
                            r_ssrc = connected_conn.rtx_ssrc
                            stream_desc = {
                                "op": 12,
                                "d": {
                                    "audio_ssrc": connected_conn.ssrc,
                                    "video_ssrc": v_ssrc,
                                    "rtx_ssrc": r_ssrc,
                                    "streams": [
                                        {
                                            "type": "video",
                                            "rid": "100",
                                            "ssrc": v_ssrc,
                                            "rtx_ssrc": r_ssrc,
                                            "active": True,
                                            "quality": 100,
                                            "max_bitrate": 2500000,
                                            "max_framerate": 30,
                                            "max_resolution": {"type": "fixed", "width": 848, "height": 480},
                                        }
                                    ],
                                },
                            }
                            connected_conn.ws.send(json.dumps(stream_desc))
                            connected_conn.send_speaking(True)
                        except Exception:
                            pass
                        self.stream_connected = True
                        self._stream_stalled_ticks = 0
                        C.ok("stream_rtc", f"stream media connection active (ssrc={connected_conn.ssrc}, msid={connected_conn.media_session_id[:12] or 'ok'})")
                        video_file = self._resolve_video_path()
                        if video_file:
                            if not connected_conn.start_media_stream(video_file):
                                C.warn("stream_rtc", "falling back to silent audio pump")
                                connected_conn.start_silence_pump()
                        else:
                            connected_conn.start_silence_pump()
                        self._try_start_science()
                        self._on_vc_state_changed()
                        if self.viewer_engine and eff_key:
                            time.sleep(0.5)
                            if self.running and self.viewer_engine:
                                self.viewer_engine.watch(eff_key)
                    finally:
                        self._stream_connecting = False

                threading.Thread(target=_connect_stream, daemon=True).start()

        elif event_type == "STREAM_DELETE":
            self._end_science_cycle()
            self.stream_connected = False
            skey = d.get("stream_key") or self.stream_key
            parts = str(skey).split(":")
            if len(parts) >= 4 and parts[0] == "guild":
                with self._vc_lock:
                    gmap = self.voice_states_by_guild.get(parts[1]) or {}
                    if parts[3] in gmap:
                        gmap[parts[3]]["self_stream"] = False
            self._on_vc_state_changed()
            if self.voice_conn and self.voice_conn._media_pump:
                self.voice_conn._media_pump.stop()
            if self.stream_conn:
                self.stream_conn.close()
                self.stream_conn = None

            if not self.running or not self.voice_connected or self._user_left_vc:
                return

            if self._stream_recreate_attempts < 3:
                self._stream_recreate_attempts += 1
                C.warn("stream", f"stream stopped by server, re-requesting Go Live in 2s (attempt {self._stream_recreate_attempts}/3)...")
                def _recreate():
                    time.sleep(2.0)
                    if self.running and self.ws and not self.ws.closed and self.voice_connected and not self._user_left_vc:
                        try:
                            self.ws.send(json.dumps({
                                "op": 18,
                                "d": {
                                    "type": "guild",
                                    "guild_id": self.guild_id,
                                    "channel_id": self.channel_id,
                                    "preferred_region": None,
                                },
                            }))
                        except Exception:
                            pass
                threading.Thread(target=_recreate, daemon=True).start()
            else:
                C.err("stream", "stream stopped repeatedly by server — stopping session to prevent rate limits.")
                self.running = False

        elif event_type == "VOICE_CONNECTION_STATUS":
            status = d.get("state", "")
            if status:
                C.info(f"voice connection status: {status}")

    def _cleanup(self, guild_id: str = "") -> None:
        C = self.console
        self.running = False
        target_guild = guild_id or self.guild_id

        self._end_science_cycle()

        if self.ws and not self.ws.closed and self.stream_key:
            try:
                self.ws.send(json.dumps({
                    "op": 19,
                    "d": {"stream_key": self.stream_key},
                }))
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

        if (self.stream_connected or self.stream_ever_active):
            counted_hours = self.counted_stream_seconds / 3600.0
            elapsed_wall = time.time() - self.start_time if self.start_time > 0 else 0.0
            if self.counted_stream_seconds >= 10:
                self.state.total_stream_hours_claimed += counted_hours
                self.state.total_stream_sessions += 1
                self.state.save()
                print()
                C.ok("stream", f"ended · {format_timer(self.counted_stream_seconds)} ({counted_hours:.2f}h) counted streaming hours ({format_timer(elapsed_wall)} total wall time)")
                end_hours = _read_streaming_badge_progress(self.state.token, self.session.super_props)
                if end_hours is not None:
                    delta = f" (+{end_hours - self._badge_start_hours:.2f}h)" if self._badge_start_hours is not None else ""
                    C.ok("badge", f"Discord Streaming badge now at {C.CYAN}{end_hours:.2f}h{C.RESET}{delta}")
                C.info(f"{C.GREY}note: badge progression typically syncs within 24-48 hours.{C.RESET}")
            else:
                print()
                if self.stream_ever_active and self.counted_stream_seconds < 10:
                    C.warn("stream", f"ended · {format_timer(0)} (0.00h) counted (viewers or /science telemetry unavailable)")
                    C.info(f"{C.GREY}hint: ensure an alt/friend is watching and cf_clearance cookie is fresh (Option 4).{C.RESET}")
                else:
                    C.info("stream session ended.")
        else:
            print()
            C.info("stream session ended.")

        C.rule()
        input(f"  {C.ORANGE}›{C.RESET} press enter to return to menu")



def inspect_profile(state: State, session: Session, console: Console) -> None:
    C = console
    if not state.has_token:
        C.err("auth", "no token saved")
        C.rule()
        input(f"  {C.ORANGE}›{C.RESET} press enter to continue")
        return

    C.info("fetching profile data from discord...")
    uid = _user_id_from_token(state.token)
    if not uid:
        status_me, me_data = _discord_api_get(ME_URL, state.token, session.super_props)
        if status_me == 200 and isinstance(me_data, dict):
            uid = str(me_data.get("id", ""))

    if not uid:
        C.err("profile", "unable to resolve user id from token")
        C.rule()
        input(f"  {C.ORANGE}›{C.RESET} press enter to continue")
        return

    url = f"{USERS_URL}/{uid}/profile?with_mutual_guilds=false&with_mutual_friends_count=false"
    try:
        p_status, data = _discord_api_get(url, state.token, session.super_props)
        if p_status != 200 or not isinstance(data, dict):
            raise RuntimeError(f"HTTP {p_status}")

        user = data.get("user", {})
        badges = data.get("badges", [])
        C.rule()
        username = user.get("username", "Unknown")
        global_name = user.get("global_name")
        display = f"{global_name} (@{username})" if global_name else f"@{username}"
        C.ok("account", f"{display} · ID: {uid}")

        if badges:
            C.info(f"badges ({len(badges)}):")
            for b in badges:
                bid = b.get("id", "badge")
                desc = b.get("description", "")
                C.info(f"  {C.CYAN}•{C.WHITE} {C.ORANGE}{bid}{C.WHITE}: {desc}")
        else:
            C.info("no public badges equipped on profile")

        b_status, b_data = _discord_api_get(BADGES_URL, state.token, session.super_props)
        if b_status == 200 and isinstance(b_data, dict) and b_data.get("badges"):
            C.rule()
            C.info(f"{C.CYAN}live level badge progress (@me/badges):{C.RESET}")
            ordered = sorted(
                (b for b in b_data.get("badges", []) if isinstance(b, dict)),
                key=lambda b: LEVEL_BADGE_IDS.index(b["badge_id"]) if b.get("badge_id") in LEVEL_BADGE_IDS else 999,
            )
            for b in ordered:
                name = b.get("name") or f"badge_{b.get('badge_id', '?')}"
                tier_info = b.get("tier") or b.get("level")
                prog = b.get("progress") or []
                if prog and isinstance(prog[0], dict):
                    cur = prog[0].get("current")
                    tgt = prog[0].get("target") or prog[0].get("next_threshold")
                    val_str = f"{cur}" if cur is not None else "?"
                    if tgt is not None:
                        val_str += f" / {tgt}"
                else:
                    val_str = "n/a"
                tier_str = f" (tier {tier_info})" if tier_info is not None else ""
                C.info(f"  {C.CYAN}•{C.WHITE} {C.ORANGE}{name}{C.WHITE}{tier_str}: {C.GREEN}{val_str}{C.RESET}")
    except Exception as exc:
        C.err("profile", f"failed to load: {exc}")

    C.rule()
    input(f"  {C.ORANGE}›{C.RESET} press enter to continue")



class StreamMaximizerApp:
    def __init__(self) -> None:
        self.console = Console()
        self.state = State.load()
        self.session: Session | None = None

    def start(self) -> None:
        C = self.console
        C.banner()
        time.sleep(0.3)

        if not self.state.has_token:
            self._prompt_token()
        else:
            C.ok("auth", "token loaded from state")
        if not self.state.has_token:
            C.err("token", "required to run")
            return

        if not self.state.has_cookie:
            C.info("auth", "fetching discord base cookies automatically...")
            if _refresh_cookie_preserving_clearance(self.state) and self.state.has_cookie:
                C.ok("auth", "base cookies obtained automatically")
            else:
                self._prompt_cookie()
        else:
            C.ok("auth", "cf_clearance cookie loaded")
        if not self.state.has_cookie:
            C.err("cookie", "required to run")
            return

        C.info("validating session...")
        self._new_session()
        try:
            ensure_token(self.state, self.session.super_props)
            C.ok("auth", "ready · analytics token cached")
        except Exception as exc:
            C.err("auth", str(exc))
            return

        if HAS_CRYPTO and HAS_DAVE:
            C.ok("crypto", "cryptography + dave.py verified (DAVE E2EE + live streaming engine ready)")
        elif HAS_CRYPTO:
            C.warn("crypto", "cryptography verified, dave.py missing — DAVE MLS frames disabled")
        else:
            C.err("crypto", "cryptography package is MISSING! Live video streaming will NOT work. Run: pip install -r requirements.txt")

        time.sleep(0.5)
        self.menu()

    def _new_session(self) -> None:
        self.session = Session.new()

    def _prompt_token(self) -> None:
        self.console.info("paste your discord account token")
        entered = input(f"  {self.console.GREY}token:{self.console.RESET} ").strip()
        if entered:
            self.state.token = entered
            self.state.save()
            self.console.ok("token", "saved")

    def _prompt_cookie(self) -> None:
        self.console.info("paste your cf_clearance cookie header")
        entered = input(f"  {self.console.GREY}cookie:{self.console.RESET} ").strip()
        if entered:
            self.state.cookie = entered
            self.state.save()
            self.console.ok("cookie", "saved")

    def _refresh(self) -> None:
        C = self.console
        C.info("paste updated token (or leave empty to keep current):")
        tok = input(f"  {C.GREY}token:{C.RESET} ").strip()
        if tok:
            self.state.token = tok
            C.ok("token", "updated")

        C.info("paste fresh cf_clearance cookie (or leave empty to keep current):")
        ck = input(f"  {C.GREY}cookie:{C.RESET} ").strip()
        if ck:
            self.state.cookie = ck
            C.ok("cookie", "updated")

        C.info("refreshing analytics token...")
        try:
            self.state.fetched_at = 0
            ensure_token(self.state, self.session.super_props)
            self._new_session()
            self.state.save()
            C.ok("auth", "refreshed successfully")
        except Exception as exc:
            C.err("auth", str(exc))
        time.sleep(1)

    def _prompt_viewer_token(self) -> None:
        C = self.console
        C.rule()
        C.info(f"{C.CYAN}Automated Alt Viewer Configuration{C.RESET}")
        C.info("Discord requires at least 1 viewer in the voice channel for hours to count.")
        C.info("Provide an alt account token to automatically join the VC and send Opcode 20 STREAM_WATCH.")
        print()
        curr = (
            self.state.viewer_token[:10] + "..." + self.state.viewer_token[-4:]
            if len(self.state.viewer_token) > 15
            else (self.state.viewer_token or "Not set")
        )
        C.info(f"current alt token: {C.ORANGE}{curr}{C.RESET}")
        print()
        entered = input(f"  {C.GREY}alt token (press enter to clear):{C.RESET} ").strip()
        self.state.viewer_token = entered
        self.state.save()
        if entered:
            C.ok("viewer", "alt viewer token saved")
        else:
            C.warn("viewer", "alt viewer token cleared (disabled)")
        time.sleep(1.2)

    def run_gateway_live_streamer(self) -> None:
        """Start a headless Go Live stream in a voice channel."""
        C = self.console
        C.rule()

        C.info(f"{C.CYAN}Streaming Badge Tiers:{C.RESET}")
        for tier, name, req_hours in STREAM_TIERS:
            symbol = "●" if self.state.total_stream_hours_claimed >= req_hours else "○"
            color = C.GREEN if self.state.total_stream_hours_claimed >= req_hours else C.GREY
            C.info(f"  {color}{symbol} Tier {tier:2d} · {C.ORANGE}{name:12s}{color} {req_hours:5,d}h{C.RESET}")
        print()

        C.info("this connects your account to discord gateway, joins a voice channel,")
        C.info("and broadcasts an active Go Live stream to accumulate streaming hours.")
        print()
        if self.state.has_viewer_token:
            C.ok("viewer", f"automated alt viewer is {C.GREEN}enabled{C.RESET} (will auto-watch via Opcode 20)")
        else:
            C.warn("rule 1", f"An alt or friend {C.YELLOW}MUST sit in the voice channel{C.RESET} - solo streams with 0 viewers do NOT count!")
            C.info("tip", f"{C.GREY}configure Option 3 in the main menu to automate the alt viewer{C.RESET}")
        C.warn("rule 2", f"Discord Settings → Data & Privacy → {C.YELLOW}'Personalize my experience'{C.RESET} must be {C.GREEN}ON{C.RESET}!")
        print()

        engine = GatewayStreamEngine(self.state, self.session, self.console)
        engine.start_stream()

    def _reset_main_token(self) -> None:
        C = self.console
        C.rule()
        C.info(f"{C.CYAN}Reset Main Account Token{C.RESET}")
        curr = (
            self.state.token[:10] + "..." + self.state.token[-4:]
            if len(self.state.token) > 15
            else (self.state.token or "Not set")
        )
        C.info(f"current main token: {C.ORANGE}{curr}{C.RESET}")
        print()
        entered = input(f"  {C.GREY}new main token (press enter to clear):{C.RESET} ").strip()
        if entered:
            self.state.token = entered
            self.state.fetched_at = 0
            self.state.save()
            try:
                ensure_token(self.state, self.session.super_props)
                self._new_session()
                self.state.save()
                C.ok("token", "main account token updated and verified")
            except Exception as exc:
                C.warn("token", f"main token saved ({exc})")
        else:
            self.state.token = ""
            self.state.analytics_token = ""
            self.state.save()
            C.warn("token", "main account token reset (cleared)")
        time.sleep(1.2)

    def _reset_alt_token(self) -> None:
        C = self.console
        C.rule()
        C.info(f"{C.CYAN}Reset Alt Account Token{C.RESET}")
        curr = (
            self.state.viewer_token[:10] + "..." + self.state.viewer_token[-4:]
            if len(self.state.viewer_token) > 15
            else (self.state.viewer_token or "Not set")
        )
        C.info(f"current alt token: {C.ORANGE}{curr}{C.RESET}")
        print()
        entered = input(f"  {C.GREY}new alt token (press enter to clear):{C.RESET} ").strip()
        self.state.viewer_token = entered
        self.state.save()
        if entered:
            C.ok("viewer", "alt account token updated")
        else:
            C.warn("viewer", "alt account token reset (cleared)")
        time.sleep(1.2)

    def menu(self) -> None:
        C = self.console
        while True:
            C.clear()
            C.banner()
            viewer_status = f"{C.GREEN}enabled{C.RESET}" if self.state.has_viewer_token else f"{C.GREY}none (optional){C.RESET}"
            C.info(f"total stream hours: {C.ORANGE}{self.state.total_stream_hours_claimed:,.1f}h{C.WHITE} ({self.state.total_stream_sessions} sessions) · alt viewer: {viewer_status}")
            C.rule()
            C.info(f"{C.ORANGE}1{C.RESET} · {C.MAGENTA}Start Live Stream{C.RESET} (Gateway AFK Go Live Broadcast)")
            C.info(f"{C.ORANGE}2{C.RESET} · Inspect Discord Profile & Badges")
            C.info(f"{C.ORANGE}3{C.RESET} · {C.CYAN}Configure Alt Viewer Token{C.RESET} ({C.GREEN}Auto Opcode 20 STREAM_WATCH{C.RESET})")
            C.info(f"{C.ORANGE}4{C.RESET} · Refresh Auth (Token & Cookie)")
            C.info(f"{C.ORANGE}5{C.RESET} · Reset Main Account Token")
            C.info(f"{C.ORANGE}6{C.RESET} · Reset Alt Account Token")
            C.info(f"{C.ORANGE}7{C.RESET} · Exit")
            C.rule()

            choice = input(f"  {C.ORANGE}›{C.RESET} ").strip()
            print()
            if choice == "1":
                self.run_gateway_live_streamer()
            elif choice == "2":
                inspect_profile(self.state, self.session, self.console)
            elif choice == "3":
                self._prompt_viewer_token()
            elif choice == "4":
                self._refresh()
            elif choice == "5":
                self._reset_main_token()
            elif choice == "6":
                self._reset_alt_token()
            elif choice in ("7", "exit", "q"):
                break
            else:
                C.warn("input", "invalid option")
                time.sleep(1)


def main() -> None:
    try:
        StreamMaximizerApp().start()
    except KeyboardInterrupt:
        print()
        Console().warn("exit", "operation interrupted by user")


if __name__ == "__main__":
    main()
