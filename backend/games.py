#!/usr/bin/env python3
from __future__ import annotations

import argparse
import atexit
import base64
import glob
import hashlib
import json
import math
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterator, Sequence

WORKSPACE_DIR = Path(__file__).resolve().parent.parent
if str(WORKSPACE_DIR) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_DIR))
STATE_STORAGE_PATH = WORKSPACE_DIR / "session.json"

from backend.rate_limiter import RATE_LIMITER  # noqa: E402
GAMETIME_PROGRESS_PATH = WORKSPACE_DIR / "gametime_progress.json"
GAMETIME_LOCK_PATH = WORKSPACE_DIR / "gametime_progress.lock"
CATALOG_CANDIDATES = (
    WORKSPACE_DIR / "data" / "games.json",
    WORKSPACE_DIR.parent / "data" / "games.json",
)
DATABASE_STORAGE_PATH = CATALOG_CANDIDATES[1]

REST_IDENTITY_URL = "https://discord.com/api/v9/users/@me?with_analytics_token=true"
DISCORD_USERS_API = "https://discord.com/api/v9/users"
TELEMETRY_INGEST_URL = "https://discord.com/api/v9/science"
UPSTREAM_METRICS_URL = "https://cordapi.dolfi.es/api/v2/properties/windows"
DISCORD_CATALOG_URL = "https://cdn.discordapp.com/detectables/games.json"

DISPATCH_BATCH_LIMIT = 50
NETWORK_COOLDOWN_SEC = 0.3
TOKEN_EXPIRY_THRESHOLD_SEC = 12 * 3600

# Discord server-side Game Time patch limits (max 24h/day, max 24h/session)
AUTO_GAME_HOURS = 0.5
AUTO_DAILY_HOURS = 24.0
MAX_GAME_HOURS = 24.0
VARIETY_DEFAULT_HOURS = 1.0

# Stand-in real desktop process limits (at most 6 game starts per hour)
MIN_STANDIN_MINUTES = 10
MIN_STANDIN_HOURS = MIN_STANDIN_MINUTES / 60.0
STANDIN_DEFAULT_GAMES = 3
STANDIN_DEFAULT_HOURS = 10.0
DISCORD_START_TIMEOUT = 120.0
DISCORD_SETTLE_SECONDS = 8.0

# Discord /users/@me/badges progressive badge IDs: Game Time (20), Game Variety (21), Streaming (19), Account Age (18)
LEVEL_BADGE_IDS = (20, 21, 19, 18)

SCHEDULE_NAME = "DiscordBadgeMaximizer GameTime"
CRON_MARK = "# DiscordBadgeMaximizer GameTime"
SCHEDULE_DEFAULT_TIME = "09:00"

DESKTOP_CLIENT_VERSION = "1.0.9253"
DESKTOP_BUILD_IDENTIFIER = 594031
PLATFORM_BUILD_IDENTIFIER = 88414
PLATFORM_OS_REVISION = "10.0.26200"
CLIENT_LOCALE = "en-US"
CLIENT_TIMEZONE = "UTC"
USER_AGENT_IDENTIFIER = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) discord/1.0.9253 Chrome/148.0.7778.280 "
    "Electron/42.7.1 Safari/537.36"
)

WINDOWS_DEVICE_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
DISCORD_PROCESS_NAMES = ("discord.exe", "discordptb.exe", "discordcanary.exe", "discorddevelopment.exe")
DISCORD_PGREP_PATTERN = "discord|discordptb|discordcanary|discord-ptb|discord-canary|discord ptb|discord canary|discord-phoenix"
OTHER_DISCORD_CLIENTS = ("Vesktop", "Equibop", "Legcord", "ArmCord", "WebCord")

_TOKEN_SHAPE = re.compile(r"[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{20,}")
_PASTE_NOISE = re.compile(r"\x1b\[20[01]~|[\u200b-\u200d\u2060\ufeff]")
_COOKIE_IN_CURL = re.compile(r"(?i)(?:-H\s*['\"]cookie:\s*|-b\s*['\"])([^'\"]+)")

# PE32+ Authenticode and MachineGuid metadata extraction script for Discord executable validation
_POWERSHELL_PE_ANALYZER = r'''
param(
  [int]$ProcessId = 0,
  [string]$Path,
  [Parameter(Mandatory = $true)][string]$UserId
)

Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;

public static class CertPubKeyHash {
  const uint X509_ASN_ENCODING = 0x00000001;
  const uint PKCS_7_ASN_ENCODING = 0x00010000;
  const uint CALG_SHA_256 = 0x0000800C;

  [StructLayout(LayoutKind.Sequential)] struct Blob { public uint cbData; public IntPtr pbData; }
  [StructLayout(LayoutKind.Sequential)] struct AlgId { public IntPtr pszObjId; public Blob Parameters; }
  [StructLayout(LayoutKind.Sequential)] struct BitBlob { public uint cbData; public IntPtr pbData; public uint cUnusedBits; }
  [StructLayout(LayoutKind.Sequential)] struct PubKeyInfo { public AlgId Algorithm; public BitBlob PublicKey; }
  [StructLayout(LayoutKind.Sequential)] struct FileTime { public uint Low; public uint High; }
  [StructLayout(LayoutKind.Sequential)]
  struct CertInfo {
    public uint Version; public Blob SerialNumber; public AlgId SignatureAlgorithm; public Blob Issuer;
    public FileTime NotBefore; public FileTime NotAfter; public Blob Subject;
    public PubKeyInfo SubjectPublicKeyInfo; public BitBlob IssuerUniqueId; public BitBlob SubjectUniqueId;
    public uint ExtensionCount; public IntPtr Extensions;
  }
  [StructLayout(LayoutKind.Sequential)]
  struct CertContext {
    public uint EncodingType; public IntPtr Encoded; public uint EncodedSize;
    public IntPtr CertInfo; public IntPtr Store;
  }

  [DllImport("crypt32.dll", SetLastError = true)]
  static extern bool CryptHashPublicKeyInfo(
    IntPtr provider, uint algid, uint flags, uint encoding, ref PubKeyInfo info, byte[] hash, ref uint hashSize);

  public static byte[] Hash(IntPtr certContext) {
    var ctx = Marshal.PtrToStructure<CertContext>(certContext);
    var info = Marshal.PtrToStructure<CertInfo>(ctx.CertInfo);
    var hash = new byte[32];
    uint hashSize = 32;
    if (!CryptHashPublicKeyInfo(IntPtr.Zero, CALG_SHA_256, 0, X509_ASN_ENCODING | PKCS_7_ASN_ENCODING, ref info.SubjectPublicKeyInfo, hash, ref hashSize) || hashSize != 32)
      throw new InvalidOperationException("CryptHashPublicKeyInfo failed");
    return hash;
  }
}
"@

if (!$Path) {
  if (!$ProcessId) { throw "Pass -Path <exe> or -ProcessId <pid>." }
  $Path = (Get-Process -Id $ProcessId).Path
}
if (!$Path) { throw "Could not resolve executable path." }

$fs = [IO.File]::Open($Path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite -bor [IO.FileShare]::Delete)
try {
  $fileSize = [UInt64]$fs.Length
  $readSize = [int][Math]::Min($fs.Length, 0x10000)
  $buf = [byte[]]::new($readSize)
  $read = $fs.Read($buf, 0, $readSize)
  if ($read -lt 0x40) { throw "File prefix is too small." }
  if ($read -ne $readSize) { [Array]::Resize([ref]$buf, $read) }
} finally {
  $fs.Dispose()
}

if ([BitConverter]::ToUInt16($buf, 0) -ne 0x5A4D) { throw "Not an MZ executable." }
$pe = [BitConverter]::ToInt32($buf, 0x3C)
if ($pe -lt 0 -or [BitConverter]::ToUInt32($buf, $pe) -ne 0x4550) { throw "Not a PE executable." }

$fh = $pe + 4
$sections = [BitConverter]::ToUInt16($buf, $fh + 2)
$timestamp = [BitConverter]::ToUInt32($buf, $fh + 4)
$optSize = [BitConverter]::ToUInt16($buf, $fh + 16)
$opt = $fh + 20
$isPe32Plus = [BitConverter]::ToUInt16($buf, $opt) -eq 0x20B
if (!$isPe32Plus) { throw "Discord only fingerprints PE32+." }
$sizeOfImage = [BitConverter]::ToUInt32($buf, $opt + 56)

$sectionTable = $opt + $optSize
$sha256 = [Security.Cryptography.SHA256]::Create()
$headerHash = $sha256.ComputeHash([byte[]]$buf[0..($sectionTable - 1)])
$sectionHash = $sha256.ComputeHash([byte[]]$buf[$sectionTable..($sectionTable + $sections * 40 - 1)])

$machineGuid = (Get-ItemProperty -Path "HKLM:\SOFTWARE\Microsoft\Cryptography" -Name MachineGuid).MachineGuid
$machineUserHash = $sha256.ComputeHash([Text.Encoding]::UTF8.GetBytes($machineGuid + $UserId))

$sig = Get-AuthenticodeSignature -LiteralPath $Path
$signed = $sig.Status -eq "Valid" -and $sig.SignerCertificate
if ($signed) {
  $name = $sig.SignerCertificate.GetNameInfo([Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false)
  $certHash = $sha256.ComputeHash([Text.Encoding]::UTF8.GetBytes($name) + [CertPubKeyHash]::Hash($sig.SignerCertificate.Handle))
} else {
  $certHash = [byte[]]::new(32)
}

$flags = 0
if ($signed) { $flags += 1 }
if ($isPe32Plus) { $flags += 2 }

$out = [byte[]](@(1, [byte]$flags) +
  [BitConverter]::GetBytes($fileSize) +
  [BitConverter]::GetBytes($timestamp) +
  [BitConverter]::GetBytes($sizeOfImage) +
  $headerHash + $machineUserHash + $sectionHash + $certHash)

$key = $sha256.ComputeHash([Text.Encoding]::UTF8.GetBytes($UserId + "https://discord.com/careers"))
for ($i = 1; $i -lt $out.Length; $i++) {
  $out[$i] = $out[$i] -bxor $key[($i - 1) -band 31]
}

[Convert]::ToBase64String($out)
'''

STUB_PREFIX = "badgemaxxer_stub_"
GAME_TIME_STUB_SOURCE = r'''using System;
using System.Drawing;
using System.Windows.Forms;
static class P {
  static Icon MakeStarIcon() {
    var bmp = new Bitmap(32, 32);
    using (var g = Graphics.FromImage(bmp)) {
      g.Clear(Color.Transparent);
      g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
      PointF c = new PointF(16f, 16f);
      float outerR = 15f, innerR = 6f;
      PointF[] pts = new PointF[10];
      for (int i = 0; i < 10; i++) {
        double angle = Math.PI / 2 * 3 + i * Math.PI / 5;
        float r = (i % 2 == 0) ? outerR : innerR;
        pts[i] = new PointF(c.X + (float)(r * Math.Cos(angle)), c.Y + (float)(r * Math.Sin(angle)));
      }
      using (var brush = new SolidBrush(Color.Gold))
        g.FillPolygon(brush, pts);
    }
    return Icon.FromHandle(bmp.GetHicon());
  }
  [STAThread] static void Main(string[] a) {
    Application.EnableVisualStyles();
    Form f = new Form();
    f.Text = System.IO.Path.GetFileNameWithoutExtension(Application.ExecutablePath);
    f.Icon = MakeStarIcon();
    f.ClientSize = new Size(320, 90);
    f.StartPosition = FormStartPosition.CenterScreen;
    f.WindowState = FormWindowState.Minimized;
    Label l = new Label(); l.Text = "Running"; l.Dock = DockStyle.Fill;
    l.TextAlign = ContentAlignment.MiddleCenter; f.Controls.Add(l);
    Application.Run(f);
  }
}
'''
OWN_STUB_NAME = f"{STUB_PREFIX}{hashlib.sha256(GAME_TIME_STUB_SOURCE.encode('utf-8')).hexdigest()[:10]}.exe"


def extract_account_snowflake(auth_token: str) -> str:
    """Decode the user snowflake ID from the prefix segment of a Discord token."""
    try:
        prefix = auth_token.split(".", 1)[0]
        padding = "=" * (-len(prefix) % 4)
        return base64.b64decode(prefix + padding).decode("utf-8")
    except Exception:
        return ""


def clean_token(raw: str) -> tuple[str, str]:
    """Sanitize pasted Discord user token and detect common paste mistakes."""
    val = _PASTE_NOISE.sub("", raw).strip().strip("\"'`").strip()
    val = re.sub(r"(?i)^(authorization\s*:\s*|bearer\s+)", "", val).strip().strip("\"'`")
    if "webpackChunk" in val or val.startswith("copy("):
        return "", "Paste the token copied by the snippet, not the snippet itself."
    if not _TOKEN_SHAPE.fullmatch(val) or not extract_account_snowflake(val).isdigit():
        return "", "Invalid token format (expected 3 dot-separated base64 parts)."
    return val, ""


def extract_cookie_header(raw: str) -> str:
    """Extract a Cookie header value from a raw header string or Copy-as-cURL snippet."""
    cleaned = _PASTE_NOISE.sub("", raw).strip()
    match = _COOKIE_IN_CURL.search(cleaned)
    if match:
        val = match.group(1).strip()
    elif cleaned.lower().startswith("curl "):
        return ""
    else:
        val = re.sub(r"(?i)^cookie\s*:\s*", "", cleaned).strip()
    if len(val) > 1 and val[0] == val[-1] and val[0] in "'\"":
        val = val[1:-1].strip()
    return val


def fetch_base_cookies(url: str = "https://discord.com/app") -> str:
    """Fetch fresh base session cookies (__dcfduid, __sdcfduid, etc.) from Discord."""
    req = urllib.request.Request(url, headers={"user-agent": USER_AGENT_IDENTIFIER})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.headers.get_all("Set-Cookie") or []
    except urllib.error.HTTPError as exc:
        raw = exc.headers.get_all("Set-Cookie") or []
    except Exception:
        return ""
    pairs = [c.split(";", 1)[0].strip() for c in raw]
    return "; ".join(p for p in pairs if "=" in p)


def build_binary_signature(account_id: str, file_path: str = "", active_pid: int = 0) -> str:
    if os.name != "nt":
        raise RuntimeError("Fingerprint generation requires a Windows runtime.")
    temp_script = Path(tempfile.gettempdir()) / f"sig_gen_{uuid.uuid4().hex}.ps1"
    temp_script.write_text(_POWERSHELL_PE_ANALYZER, encoding="utf-8")
    try:
        cmd = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(temp_script), "-UserId", account_id,
        ]
        cmd += ["-ProcessId", str(active_pid)] if active_pid else ["-Path", file_path]
        execution = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    finally:
        try:
            temp_script.unlink()
        except OSError:
            pass
    if execution.returncode != 0:
        err_msg = (execution.stderr or execution.stdout or "").strip().splitlines()
        raise RuntimeError(err_msg[-1] if err_msg else "PowerShell fingerprint generation failed.")
    lines = [line.strip() for line in execution.stdout.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("Fingerprint generator yielded empty output.")
    return lines[-1]


class TerminalInterface:
    COLOR_ALERT = "\x1b[91m"
    COLOR_PRIMARY = "\x1b[38;5;208m"
    COLOR_SUCCESS = "\x1b[92m"
    COLOR_NOTICE = "\x1b[93m"
    COLOR_TEXT = "\x1b[97m"
    COLOR_MUTED = "\x1b[90m"
    COLOR_CYAN = "\x1b[96m"
    COLOR_RESET = "\x1b[0m"
    DIVIDER = "─" * 46

    def __init__(self) -> None:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
        if sys.platform == "win32":
            self._activate_vt_processing()

    @staticmethod
    def _activate_vt_processing() -> None:
        import ctypes
        kernel = ctypes.windll.kernel32
        stdout_handle = kernel.GetStdHandle(-11)
        flags = ctypes.c_uint32()
        if kernel.GetConsoleMode(stdout_handle, ctypes.byref(flags)):
            kernel.SetConsoleMode(stdout_handle, flags.value | 0x0004)

    def _render_timestamp(self) -> str:
        return f"{self.COLOR_MUTED}{time.strftime('%H:%M:%S')}{self.COLOR_RESET}"

    def write_status(self, symbol: str, target: str, message: str, color: str) -> None:
        print(
            f"  {self._render_timestamp()} {symbol} {self.COLOR_TEXT}{target}{self.COLOR_RESET} "
            f"{self.COLOR_MUTED}·{self.COLOR_RESET} {color}{message}{self.COLOR_RESET}"
        )

    def success(self, target: str, message: str) -> None:
        self.write_status(f"{self.COLOR_SUCCESS}✓{self.COLOR_RESET}", target, message, self.COLOR_SUCCESS)

    def dispatched(self, target: str, message: str) -> None:
        self.write_status(
            f"{self.COLOR_MUTED}·{self.COLOR_RESET} {self.COLOR_SUCCESS}posted{self.COLOR_RESET}",
            target,
            message,
            self.COLOR_SUCCESS,
        )

    def warning(self, target: str, message: str) -> None:
        self.write_status(f"{self.COLOR_NOTICE}!{self.COLOR_RESET}", target, message, self.COLOR_NOTICE)

    def failure(self, target: str, message: str) -> None:
        self.write_status(f"{self.COLOR_ALERT}✗{self.COLOR_RESET}", target, message, self.COLOR_ALERT)

    def log(self, message: str) -> None:
        print(f"  {self._render_timestamp()} {self.COLOR_MUTED}·{self.COLOR_RESET} {self.COLOR_TEXT}{message}{self.COLOR_RESET}")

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

    def separator(self, char: str = "─") -> None:
        width = self.get_terminal_size()
        print(f"{self.COLOR_CYAN}{char * width}{self.COLOR_RESET}")

    def clear_viewport(self) -> None:
        print("\x1b[2J\x1b[3J\x1b[H", end="")

    def display_header(self) -> None:
        self.clear_viewport()
        width = self.get_terminal_size()
        border = self.create_border("═")
        title = "DISCORD BADGE MAXIMIZER"
        subtitle = "Game Time (24h Daily & Desktop Stand-Ins) + Variety Engine"
        pad_t = " " * max(0, (width - len(title) - 2) // 2)
        pad_t_r = " " * max(0, width - len(title) - 2 - len(pad_t))
        pad_s = " " * max(0, (width - len(subtitle) - 2) // 2)
        pad_s_r = " " * max(0, width - len(subtitle) - 2 - len(pad_s))
        print()
        print(f"{self.COLOR_CYAN}╔{border}╗{self.COLOR_RESET}")
        print(f"{self.COLOR_CYAN}║{self.COLOR_RESET}{pad_t}{self.COLOR_TEXT}{title}{self.COLOR_RESET}{pad_t_r}{self.COLOR_CYAN}║{self.COLOR_RESET}")
        print(f"{self.COLOR_CYAN}║{self.COLOR_RESET}{pad_s}{self.COLOR_MUTED}{subtitle}{self.COLOR_RESET}{pad_s_r}{self.COLOR_CYAN}║{self.COLOR_RESET}")
        print(f"{self.COLOR_CYAN}╚{border}╝{self.COLOR_RESET}")
        print()


@dataclass
class AccountSessionState:
    token: str = ""
    cookie: str = ""
    fingerprint: str = ""
    analytics_token: str = ""
    fetched_at: int = 0
    used_games: list[str] = field(default_factory=list)
    total_games_claimed: int = 0
    total_hours_claimed: float = 0.0

    @classmethod
    def restore(cls) -> "AccountSessionState":
        if STATE_STORAGE_PATH.exists():
            try:
                raw_data = json.loads(STATE_STORAGE_PATH.read_text(encoding="utf-8"))
                known_keys = set(cls().__dict__.keys())
                instance = cls(**{k: v for k, v in raw_data.items() if k in known_keys and k != "used_games"})
                instance.used_games = raw_data.get("used_games", [])
                return instance
            except Exception:
                pass
        return cls()

    def persist(self) -> None:
        existing = {}
        if STATE_STORAGE_PATH.exists():
            try:
                existing = json.loads(STATE_STORAGE_PATH.read_text(encoding="utf-8"))
            except Exception:
                pass
        existing.update(asdict(self))
        STATE_STORAGE_PATH.write_text(json.dumps(existing, indent=2), encoding="utf-8")

    @property
    def requires_refresh(self) -> bool:
        return not self.analytics_token or (time.time() - self.fetched_at) > TOKEN_EXPIRY_THRESHOLD_SEC

    @property
    def has_credentials(self) -> bool:
        return bool(self.token.strip()) and bool(self.cookie.strip())


class DailyGameTimeProgress:
    """Tracks catalog cursor and 24h daily Game Time allowance across runs."""

    def __init__(self, path: Path = GAMETIME_PROGRESS_PATH) -> None:
        self.path = path
        self.index = 0
        self.last_id = ""
        self.games = 0
        self.hours = 0.0
        self.runs = 0
        self.updated = ""
        self.last_result = ""
        self.day = ""
        self.day_hours = 0.0
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            self.day = str(data.get("day", ""))
            self.day_hours = max(0.0, float(data.get("day_hours", 0.0)))
            self.index = max(0, int(data.get("index", 0)))
            self.last_id = str(data.get("last_id", ""))
            self.games = max(0, int(data.get("games", 0)))
            self.hours = max(0.0, float(data.get("hours", 0.0)))
            self.runs = max(0, int(data.get("runs", 0)))
            self.updated = str(data.get("updated", ""))
            self.last_result = str(data.get("last_result", ""))
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def save(self) -> None:
        data = {
            "index": self.index,
            "last_id": self.last_id,
            "games": self.games,
            "hours": round(self.hours, 4),
            "runs": self.runs,
            "updated": self.updated,
            "last_result": self.last_result,
            "day": self.day,
            "day_hours": round(self.day_hours, 4),
        }
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass

    def resume_index(self, titles: Sequence["DetectableTitle"]) -> int:
        idx = min(self.index, len(titles))
        if self.last_id and idx > 0 and titles[idx - 1].title_id != self.last_id:
            for pos, title in enumerate(titles):
                if title.title_id == self.last_id:
                    return pos + 1
        return idx

    def hours_today(self) -> float:
        return self.day_hours if self.day == time.strftime("%Y-%m-%d") else 0.0

    def titles_left_today(self) -> int:
        return max(0, int((AUTO_DAILY_HOURS - self.hours_today() + 1e-9) // AUTO_GAME_HOURS))

    def mark(
        self,
        position: int,
        title: "DetectableTitle",
        ran_hours: float,
        credited: bool,
        advance: bool = True,
        save: bool = True,
    ) -> None:
        if advance:
            self.index = position + 1
            self.last_id = title.title_id
        self.day_hours = self.hours_today() + ran_hours
        self.day = time.strftime("%Y-%m-%d")
        self.hours += ran_hours
        self.games += 1 if credited else 0
        self.updated = time.strftime("%Y-%m-%d %H:%M:%S")
        if save:
            self.save()


class RunLock:
    """Non-blocking file lock preventing overlapping daily Game Time runs."""

    def __init__(self, path: Path = GAMETIME_LOCK_PATH) -> None:
        self.path = path
        self.fh = None

    def acquire(self) -> bool:
        try:
            self.fh = open(self.path, "a+")
            self.fh.seek(0, 2)
            if self.fh.tell() == 0:
                self.fh.write("0")
                self.fh.flush()
            self.fh.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.release()
            return False

    def release(self) -> None:
        if self.fh is None:
            return
        try:
            if os.name == "nt":
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        try:
            self.fh.close()
        except OSError:
            pass
        self.fh = None


def generate_fallback_properties() -> dict:
    return {
        "os": "Windows",
        "browser": "Discord Client",
        "release_channel": "stable",
        "client_version": DESKTOP_CLIENT_VERSION,
        "os_version": PLATFORM_OS_REVISION,
        "os_arch": "x64",
        "app_arch": "x64",
        "system_locale": CLIENT_LOCALE,
        "has_client_mods": False,
        "browser_user_agent": USER_AGENT_IDENTIFIER,
        "browser_version": "42.7.1",
        "os_sdk_version": "26200",
        "client_build_number": DESKTOP_BUILD_IDENTIFIER,
        "native_build_number": PLATFORM_BUILD_IDENTIFIER,
        "client_event_source": None,
        "client_app_state": "focused",
    }


def assemble_super_properties(signature_id: str, session_id: str) -> str:
    try:
        network_req = urllib.request.Request(
            UPSTREAM_METRICS_URL,
            method="POST",
            data=b"{}",
            headers={"content-type": "application/json", "user-agent": USER_AGENT_IDENTIFIER},
        )
        with urllib.request.urlopen(network_req, timeout=10) as net_resp:
            properties_payload = json.loads(net_resp.read().decode("utf-8"))["properties"]
    except Exception:
        properties_payload = generate_fallback_properties()

    properties_payload["client_launch_id"] = str(uuid.uuid4())
    properties_payload["launch_signature"] = signature_id
    properties_payload["client_heartbeat_session_id"] = session_id
    serialized = json.dumps(properties_payload, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(serialized).decode("ascii")


def _ua_from_super_props(super_props_b64: str) -> str:
    if super_props_b64:
        try:
            raw = base64.b64decode(super_props_b64).decode("utf-8")
            parsed = json.loads(raw)
            ua = parsed.get("browser_user_agent") if isinstance(parsed, dict) else ""
            if ua:
                return str(ua)
        except Exception:
            pass
    return USER_AGENT_IDENTIFIER


def request_analytics_credential(auth_token: str, super_properties_b64: str) -> str:
    headers = {
        "authorization": auth_token,
        "user-agent": _ua_from_super_props(super_properties_b64),
        "x-super-properties": super_properties_b64,
    }
    status, parsed, _ = RATE_LIMITER.request_json(
        REST_IDENTITY_URL,
        method="GET",
        headers=headers,
        token=auth_token,
        timeout=15,
    )
    if status != 200 or not isinstance(parsed, dict):
        raise RuntimeError(f"Authentication rejected by endpoint (HTTP {status})")

    credential = parsed.get("analytics_token")
    if not credential:
        raise RuntimeError("Upstream response omitted analytics_token field.")
    return credential


def synchronize_credentials(state: AccountSessionState, super_props_b64: str) -> None:
    if not state.requires_refresh:
        return
    state.analytics_token = request_analytics_credential(state.token, super_props_b64)
    state.fetched_at = int(time.time())
    state.persist()


def refresh_cookie_preserving_clearance(state: AccountSessionState) -> tuple[bool, str]:
    """Fetch fresh base cookies from discord.com while preserving saved cf_clearance."""
    saved = state.cookie or ""
    fresh = fetch_base_cookies()
    if not fresh:
        if saved:
            return True, "kept existing cookie (auto-fetch unreachable)"
        return False, "could not fetch cookie automatically"
    clearance = re.search(r"cf_clearance=[^;\s]+", saved)
    if clearance and "cf_clearance=" not in fresh:
        fresh += "; " + clearance.group(0)
    state.cookie = fresh
    state.persist()
    suffix = " (cf_clearance preserved)" if clearance else ""
    return True, f"fresh base cookie fetched{suffix}"


@dataclass(frozen=True)
class RuntimeClientContext:
    heartbeat_session_id: str
    launch_signature_id: str
    encoded_properties: str

    @classmethod
    def initialize(cls) -> "RuntimeClientContext":
        hb_session = str(uuid.uuid4())
        launch_sig = str(uuid.uuid4())
        return cls(hb_session, launch_sig, assemble_super_properties(launch_sig, hb_session))


@dataclass(frozen=True)
class DetectableTitle:
    title_id: str
    display_name: str
    binary_name: str


def is_safe_binary_name(name: object) -> bool:
    """Validate Windows executable path segments to block traversal and device names."""
    if not isinstance(name, str) or not name:
        return False
    return all(
        part
        and part not in (".", "..")
        and part == part.rstrip(". ")
        and part.split(".")[0].upper() not in WINDOWS_DEVICE_NAMES
        and not any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)
        for part in name.split("/")
    )


def identify_windows_binary(game_record: dict) -> str:
    bad_tokens = ("launcher", "updater", "crash", "helper", "unins", "setup", "install", "bootstrap", "-test")
    candidates: list[tuple[int, int, str]] = []
    for idx, target in enumerate(game_record.get("executables", [])):
        if target.get("os") != "win32":
            continue
        name = target.get("name")
        if not is_safe_binary_name(name):
            continue
        low = str(name).lower()
        base = low.split("/")[-1]
        score = 0
        if target.get("is_launcher"):
            score += 100
        if any(tok in base for tok in bad_tokens):
            score += 50
        if "shipping" in base:
            score -= 10
        candidates.append((score, idx, name))
    if candidates:
        candidates.sort(key=lambda x: (x[0], x[1]))
        return candidates[0][2]
    return "game.exe"


def fetch_remote_catalog() -> str:
    req = urllib.request.Request(DISCORD_CATALOG_URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        content = resp.read().decode("utf-8")
    try:
        DATABASE_STORAGE_PATH.parent.mkdir(parents=True, exist_ok=True)
        DATABASE_STORAGE_PATH.write_text(content, encoding="utf-8")
    except OSError:
        pass
    return content


def parse_catalog_entries(raw_json: str) -> list[DetectableTitle]:
    payload = json.loads(raw_json)
    catalog: list[DetectableTitle] = []
    registered_ids: set[str] = set()

    for item in payload:
        record_id = str(item.get("id", ""))
        if not record_id.isdigit() or record_id in registered_ids:
            continue
        if not any(entry.get("os") == "win32" and is_safe_binary_name(entry.get("name")) for entry in item.get("executables", [])):
            continue
        registered_ids.add(record_id)
        catalog.append(DetectableTitle(record_id, item.get("name", "Unknown Game"), identify_windows_binary(item)))

    return catalog


def load_game_catalog() -> list[DetectableTitle]:
    for path in CATALOG_CANDIDATES:
        if path.exists():
            cached_content = path.read_text(encoding="utf-8").strip()
            if cached_content:
                try:
                    titles = parse_catalog_entries(cached_content)
                    if titles:
                        return titles
                except (json.JSONDecodeError, ValueError):
                    pass
    try:
        return parse_catalog_entries(fetch_remote_catalog())
    except Exception:
        return []


class TelemetryEventFabricator:
    def __init__(self, state: AccountSessionState, context: RuntimeClientContext) -> None:
        self.state = state
        self.context = context
        self._sequence_index = 0

    def _increment_sequence(self) -> int:
        self._sequence_index += 1
        return self._sequence_index

    def construct_launch_payload(self, title: DetectableTitle) -> dict:
        timestamp_now = int(time.time() * 1000)
        attributes = {
            "client_track_timestamp": timestamp_now,
            "client_heartbeat_session_id": self.context.heartbeat_session_id,
            "event_sequence_number": self._increment_sequence(),
            "game": title.display_name,
            "game_id": title.title_id,
            "verified": True,
            "elevated": False,
            "is_launcher": False,
            "game_platform": "desktop",
            "detection_method": "verified_game",
            "is_overlay_enabled": False,
            "is_overlay_game_enabled": True,
            "is_overlay_game_source": "OOP_DEFAULT_DATABASE",
            "fullscreen_type": "UNKNOWN",
            "hardware_display_count": 1,
            "overlay_method": "Disabled",
            "activity_status_enabled": True,
            "activity_status_shared_guilds": [],
            "current_user_status": "online",
            "game_detection_enabled": True,
            "executable_path": title.binary_name,
            "voice_channel_id": None,
            "voice_channel_type": None,
            "voice_channel_bitrate": None,
            "voice_channel_guild_id": None,
            "hidden_by_distributor": False,
            "game_metadata": None,
            "executable_fingerprint": self.state.fingerprint,
            "client_performance_cpu": None,
            "client_performance_memory": None,
            "cpu_core_count": None,
            "accessibility_features": 0,
            "rendered_locale": CLIENT_LOCALE,
            "launch_signature": self.context.launch_signature_id,
            "client_rtc_state": None,
            "client_app_state": "focused",
            "client_send_timestamp": timestamp_now,
        }
        if not self.state.fingerprint:
            attributes.pop("executable_fingerprint", None)
        return {"type": "launch_game", "properties": attributes}

    def construct_heartbeat_payload(
        self,
        title: DetectableTitle,
        duration_ms: int,
        session_token: str,
        is_initial: bool,
        is_final: bool,
        event_time_ms: int | None = None,
    ) -> dict:
        tracked_time = int(time.time() * 1000) if event_time_ms is None else event_time_ms
        return {
            "type": "running_game_heartbeat",
            "properties": {
                "client_track_timestamp": tracked_time,
                "client_heartbeat_session_id": self.context.heartbeat_session_id,
                "event_sequence_number": self._increment_sequence(),
                "game_id": title.title_id,
                "game_name": title.display_name,
                "game_metadata": None,
                "game_executable": title.binary_name,
                "game_detection_enabled": True,
                "initial_heartbeat": is_initial,
                "final_heartbeat": is_final,
                "game_session_id": session_token,
                "duration_tracked_ms": duration_ms,
                "rtc_connection_id": None,
                "media_session_id": None,
                "launch_signature": self.context.launch_signature_id,
                "client_app_state": "focused",
                "client_send_timestamp": tracked_time,
            },
        }

    def assemble_complete_session(self, title: DetectableTitle, duration_ms: int) -> list[dict]:
        session_id = str(uuid.uuid4())
        current_time = int(time.time() * 1000)
        origin_time = current_time - duration_ms
        if origin_time < 0:
            origin_time = current_time

        return [
            self.construct_heartbeat_payload(title, 0, session_id, is_initial=True, is_final=False, event_time_ms=origin_time),
            self.construct_launch_payload(title),
            self.construct_heartbeat_payload(title, duration_ms, session_id, is_initial=False, is_final=True, event_time_ms=current_time),
        ]

    def post_telemetry_batch(self, events: Sequence[dict]) -> int:
        envelope = {"token": self.state.analytics_token, "events": list(events)}
        encoded_body = json.dumps(envelope).encode("utf-8")
        network_headers = {
            "accept": "*/*",
            "accept-language": CLIENT_LOCALE,
            "authorization": self.state.token,
            "content-type": "application/json",
            "cookie": self.state.cookie,
            "origin": "https://discord.com",
            "referer": "https://discord.com/channels/@me",
            "user-agent": _ua_from_super_props(self.context.encoded_properties),
            "x-debug-options": "bugReporterEnabled",
            "x-discord-locale": CLIENT_LOCALE,
            "x-discord-timezone": CLIENT_TIMEZONE,
            "x-super-properties": self.context.encoded_properties,
        }

        status, _, _ = RATE_LIMITER.request_bytes(
            TELEMETRY_INGEST_URL,
            method="POST",
            headers=network_headers,
            data=encoded_body,
            token=self.state.token,
            timeout=15,
            max_retries=3,
        )
        return status


def segment_collection(items: Sequence[DetectableTitle], chunk_size: int) -> Iterator[Sequence[DetectableTitle]]:
    for idx in range(0, len(items), chunk_size):
        yield items[idx:idx + chunk_size]


class IngestionPipeline:
    def __init__(self, fabricator: TelemetryEventFabricator, terminal: TerminalInterface) -> None:
        self.fabricator = fabricator
        self.terminal = terminal
        self.accepted_ids: list[str] = []

    def execute_stream(self, titles: Sequence[DetectableTitle], session_builder) -> int:
        total_records = len(titles)
        processed_successfully = 0

        for batch_index, partition in enumerate(segment_collection(titles, DISPATCH_BATCH_LIMIT), start=1):
            accumulated_events = []
            for target in partition:
                accumulated_events.extend(session_builder(target))

            http_status = self.fabricator.post_telemetry_batch(accumulated_events)
            if http_status == 204:
                processed_successfully += len(partition)
                self.accepted_ids.extend(target.title_id for target in partition)
                self.terminal.dispatched(f"batch {batch_index}", f"{processed_successfully}/{total_records} titles accepted")
            elif http_status in (401, 403):
                self.terminal.failure(
                    f"batch {batch_index}",
                    f"[{http_status}] Authentication failed or Cloudflare blocked. Refresh token/cookie via Option 5.",
                )
                return processed_successfully
            else:
                reason = "network error" if http_status == 0 else f"HTTP {http_status}"
                self.terminal.warning(f"batch {batch_index}", f"{reason}, batch skipped")

            time.sleep(NETWORK_COOLDOWN_SEC)

        return processed_successfully


def _stub_cache_dir() -> Path:
    cache_dir = Path(tempfile.gettempdir()) / "discord_badge_maximizer_stubs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _find_csc() -> str | None:
    windir = os.environ.get("SystemRoot", r"C:\Windows")
    for fw in ("Framework64", "Framework"):
        path = os.path.join(windir, "Microsoft.NET", fw, "v4.0.30319", "csc.exe")
        if os.path.exists(path):
            return path
    return None


def _ensure_own_stub() -> Path | None:
    if os.name != "nt":
        return None
    cache_dir = _stub_cache_dir()
    out = cache_dir / OWN_STUB_NAME
    if out.exists() and out.stat().st_size > 0:
        return out
    csc = _find_csc()
    if not csc:
        return None
    src = cache_dir / "stub_src.cs"
    try:
        src.write_text(GAME_TIME_STUB_SOURCE, encoding="utf-8")
        cmd = [
            csc, "/nologo", "/optimize+", "/target:winexe",
            "/r:System.Windows.Forms.dll", "/r:System.Drawing.dll", f"/out:{out}", str(src),
        ]
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=90,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if res.returncode != 0 or not out.exists():
            return None
        return out
    except Exception:
        return None
    finally:
        try:
            src.unlink()
        except OSError:
            pass


def _stub_candidates(show_window: bool = True) -> list[tuple[str, list[str], bool]]:
    out: list[tuple[str, list[str], bool]] = []
    if show_window:
        own = _ensure_own_stub()
        if own:
            out.append((str(own), [], False))
    if os.name == "nt":
        sys32 = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")
        for exe, args, pipe in (
            ("ping.exe", ["-t", "127.0.0.1"], False),
            ("findstr.exe", ["x"], True),
            ("sort.exe", [], True),
            ("find.exe", ["x"], True),
        ):
            path = os.path.join(sys32, exe)
            if os.path.exists(path):
                out.append((path, args, pipe))
    else:
        sleep = shutil.which("sleep")
        if sleep:
            out.append((sleep, ["2147483647"], False))
    out.append((sys.executable, ["-c", "import time; time.sleep(10**9)"], False))
    return out


class StandInProcess:
    """Runs a harmless dummy executable disguised under a detectable game's binary path."""

    def __init__(self, name: str, exe: str, show_window: bool = True) -> None:
        self.name = name
        self.exe = exe
        self.show_window = show_window
        self.root: Path | None = None
        self.proc: subprocess.Popen | None = None
        self.stub = ""

    def start(self) -> None:
        if not is_safe_binary_name(self.exe):
            raise RuntimeError(f"unsafe executable name {self.exe!r}")
        errors: list[str] = []
        base_dir = _stub_cache_dir()
        for stub, args, pipe in _stub_candidates(self.show_window):
            self.root = Path(tempfile.mkdtemp(prefix="bm_", dir=str(base_dir)))
            target = self.root / self.exe
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(stub, target)
                if os.path.basename(stub).startswith(STUB_PREFIX):
                    with open(target, "ab") as fh:
                        fh.write(os.urandom(random.randint(256, 4096)))
                if os.name != "nt":
                    target.chmod(0o755)
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
                si = None
                if os.name == "nt" and not self.show_window:
                    si = subprocess.STARTUPINFO()
                    si.dwFlags = subprocess.STARTF_USESHOWWINDOW
                    si.wShowWindow = 0
                self.proc = subprocess.Popen(
                    [str(target), *args],
                    cwd=str(target.parent),
                    stdin=subprocess.PIPE if pipe else subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                    startupinfo=si,
                )
                time.sleep(1.0)
                if self.proc.poll() is None:
                    self.stub = os.path.basename(stub)
                    return
                errors.append(f"{os.path.basename(stub)} exited with code {self.proc.returncode}")
            except Exception as exc:
                errors.append(f"{os.path.basename(stub)}: {exc}")
            self.stop()
        raise RuntimeError("; ".join(errors) or "no stand-in binary available")

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        if self.proc is not None:
            try:
                if self.proc.stdin:
                    self.proc.stdin.close()
            except Exception:
                pass
            try:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=3)
            except Exception:
                pass
            self.proc = None
        if self.root is not None:
            for _ in range(10):
                try:
                    shutil.rmtree(self.root)
                    break
                except Exception:
                    time.sleep(0.3)
            else:
                shutil.rmtree(self.root, ignore_errors=True)
            self.root = None


ACTIVE_STAND_INS: list[StandInProcess] = []
ACTIVE_STAND_INS_LOCK = threading.Lock()


def _cleanup_stand_ins() -> None:
    with ACTIVE_STAND_INS_LOCK:
        items = list(ACTIVE_STAND_INS)
        ACTIVE_STAND_INS.clear()
    for item in items:
        item.stop()


atexit.register(_cleanup_stand_ins)


def _discord_running() -> bool:
    try:
        if os.name == "nt":
            out = subprocess.run(
                ["tasklist", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                errors="ignore",
                timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.lower()
            return any(f'"{name}"' in out for name in DISCORD_PROCESS_NAMES)
        uid = str(os.geteuid())
        if subprocess.run(["pgrep", "-u", uid, "-ix", DISCORD_PGREP_PATTERN], capture_output=True, timeout=10).returncode == 0:
            return True
        return subprocess.run(
            ["pgrep", "-u", uid, "-f", r"discord(-ptb|-canary)?/(resources/)?app\.asar"],
            capture_output=True,
            timeout=10,
        ).returncode == 0
    except Exception:
        return False


def _other_discord_client() -> str:
    if os.name == "nt":
        return ""
    for name in OTHER_DISCORD_CLIENTS:
        try:
            if subprocess.run(
                ["pgrep", "-u", str(os.geteuid()), "-if", name.lower()],
                capture_output=True,
                timeout=10,
            ).returncode == 0:
                return name
        except Exception:
            return ""
    return ""


def _any_discord_client_running() -> bool:
    return _discord_running() or bool(_other_discord_client())


def _discord_ipc_ready() -> bool:
    try:
        if os.name == "nt":
            try:
                if any(n.lower().startswith("discord-ipc-") for n in os.listdir("\\\\.\\pipe\\")):
                    return True
            except OSError:
                pass
            return any(os.path.exists(f"\\\\.\\pipe\\discord-ipc-{i}") for i in range(10))
        runtimes = [os.environ.get("XDG_RUNTIME_DIR"), os.environ.get("TMPDIR"), "/tmp"]
        return any(
            glob.glob(os.path.join(r, "discord-ipc-*")) for r in dict.fromkeys(x for x in runtimes if x)
        )
    except Exception:
        return False


def _launch_discord() -> bool:
    quiet = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    try:
        if os.name == "nt":
            local = os.environ.get("LOCALAPPDATA")
            detached = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            if local:
                for folder, exe in (("Discord", "Discord.exe"), ("DiscordPTB", "DiscordPTB.exe"), ("DiscordCanary", "DiscordCanary.exe")):
                    updater = Path(local) / folder / "Update.exe"
                    if updater.exists():
                        subprocess.Popen([str(updater), "--processStart", exe], creationflags=detached, close_fds=True, **quiet)
                        return True
            os.startfile("discord://")
            return True
        for name in ("discord", "Discord", "discord-ptb", "discord-canary"):
            path = shutil.which(name)
            if path:
                subprocess.Popen([path], start_new_session=True, **quiet)
                return True
    except Exception:
        pass
    return False


def _ensure_discord_desktop_ready(T: TerminalInterface) -> bool:
    if _discord_running():
        T.success("discord", "official desktop client detected")
        return True
    other = _other_discord_client()
    if other:
        if _discord_ipc_ready():
            T.success("discord", f"{other} detected (Rich Presence IPC ready)")
            return True
        T.failure("discord", f"{other} is open but Rich Presence (arRPC) is off. Enable it in {other} settings to detect games.")
        return False
    T.warning("discord", "desktop app is not running. Attempting to start it...")
    _launch_discord()
    start = time.time()
    try:
        while not _discord_running():
            if time.time() - start > DISCORD_START_TIMEOUT:
                T.failure("discord", f"Discord desktop app did not start within {DISCORD_START_TIMEOUT:g}s")
                return False
            time.sleep(1.0)
        T.log("Discord started, waiting for IPC readiness...")
        while not _discord_ipc_ready():
            if time.time() - start > DISCORD_START_TIMEOUT:
                break
            time.sleep(1.0)
        time.sleep(DISCORD_SETTLE_SECONDS)
    except KeyboardInterrupt:
        T.warning("discord", "cancelled")
        return False
    T.success("discord", "desktop client is ready")
    return True


def _folder_variant(title: DetectableTitle) -> str | None:
    folder = "".join(c for c in title.display_name if c not in '<>:"/\\|?*').strip().rstrip(".")
    base = title.binary_name.split("/")[-1]
    if not folder or not base:
        return None
    cand = f"{folder}/{base}"
    if cand.lower() == title.binary_name.lower() or not is_safe_binary_name(cand):
        return None
    return cand


def _normalize_time(text: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", text.strip())
    if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
        return None
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _console_python() -> str:
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe" and exe.with_name("python.exe").exists():
        return str(exe.with_name("python.exe"))
    return str(exe)


def _read_crontab() -> list[str]:
    if not shutil.which("crontab"):
        raise OSError("crontab was not found, install cron first")
    result = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
    if result.returncode != 0:
        if "no crontab" in (result.stderr or "").lower():
            return []
        raise OSError("could not read crontab: " + (result.stderr or result.stdout).strip())
    return result.stdout.splitlines()


def _write_crontab(lines: list[str]) -> None:
    text = "\n".join(lines) + "\n" if lines else ""
    result = subprocess.run(["crontab", "-"], input=text, capture_output=True, text=True)
    if result.returncode != 0:
        raise OSError("could not write crontab: " + (result.stderr or result.stdout).strip())


def install_daily_schedule(at: str) -> int:
    when = _normalize_time(at)
    if not when:
        print(f"Bad time {at!r}, use HH:MM in 24-hour format.")
        return 2
    script = Path(__file__).resolve()
    if sys.platform == "win32":
        command = f'"{_console_python()}" "{script}" --run'
        result = subprocess.run(
            ["schtasks", "/Create", "/TN", SCHEDULE_NAME, "/TR", command, "/SC", "DAILY", "/ST", when, "/F"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print("schtasks failed: " + (result.stderr or result.stdout).strip())
            return 1
        print(f"Scheduled '{SCHEDULE_NAME}' daily at {when}.")
        print(f"Submits up to {AUTO_DAILY_HOURS:g}h/day ({int(AUTO_DAILY_HOURS // AUTO_GAME_HOURS)} titles at {AUTO_GAME_HOURS:g}h each).")
        print(f'Remove with: python "{script}" --remove')
        return 0
    if sys.platform.startswith("linux"):
        try:
            existing = _read_crontab()
            hour, minute = when.split(":")
            cmd = f"{shlex.quote(sys.executable)} {shlex.quote(str(script))} --run"
            line = f"{int(minute)} {int(hour)} * * * {cmd} {CRON_MARK}".replace("%", "\\%")
            _write_crontab([ln for ln in existing if CRON_MARK not in ln] + [line])
        except OSError as exc:
            print(str(exc))
            return 1
        print(f"Added daily cron job at {when} ({CRON_MARK[2:]}).")
        print(f"Remove with: {shlex.quote(sys.executable)} {shlex.quote(str(script))} --remove")
        return 0
    print("Scheduled tasks are supported on Windows Task Scheduler and Linux cron.")
    return 2


def remove_daily_schedule() -> int:
    if sys.platform == "win32":
        result = subprocess.run(["schtasks", "/Delete", "/TN", SCHEDULE_NAME, "/F"], capture_output=True, text=True)
        if result.returncode != 0:
            print("schtasks failed: " + (result.stderr or result.stdout).strip())
            return 1
        print(f"Removed '{SCHEDULE_NAME}'.")
        try:
            (Path(__file__).resolve().parent / "gametime_run.cmd").unlink(missing_ok=True)
        except OSError:
            pass
        return 0
    if sys.platform.startswith("linux"):
        try:
            existing = _read_crontab()
            kept = [ln for ln in existing if CRON_MARK not in ln]
            if len(kept) == len(existing):
                print("No scheduled Game Time cron job found.")
                return 0
            _write_crontab(kept)
            print("Removed scheduled Game Time cron job.")
            return 0
        except OSError as exc:
            print(str(exc))
            return 1
    print("No scheduled task supported on this OS.")
    return 2


def print_gametime_status() -> int:
    p = DailyGameTimeProgress()
    print(f"titles passed  : {p.index:,d}")
    print(f"games run      : {p.games:,d}")
    print(f"hours added    : {p.hours:,.2f}h")
    print(f"hours today    : {p.hours_today():,.2f}h / {AUTO_DAILY_HOURS:g}h")
    print(f"daily runs     : {p.runs}")
    print(f"last update    : {p.updated or 'never'}")
    print(f"last result    : {p.last_result or '-'}")
    scheduled: bool | None = None
    if sys.platform == "win32":
        scheduled = subprocess.run(["schtasks", "/Query", "/TN", SCHEDULE_NAME], capture_output=True, text=True).returncode == 0
    elif sys.platform.startswith("linux"):
        try:
            scheduled = any(CRON_MARK in ln for ln in _read_crontab())
        except OSError:
            scheduled = None
    if scheduled is not None:
        print(f"daily task     : {'scheduled' if scheduled else 'not scheduled'}")
    return 0


class ApplicationController:
    def __init__(self) -> None:
        self.terminal = TerminalInterface()
        self.state = AccountSessionState.restore()
        self.runtime_context: RuntimeClientContext | None = None
        self.fabricator: TelemetryEventFabricator | None = None
        self.catalog: list[DetectableTitle] = []

    def start(self) -> None:
        self.terminal.display_header()
        time.sleep(0.2)

        if not self.state.token:
            self._prompt_account_token()
        else:
            self.terminal.success("auth", "User token loaded from state")

        if not self.state.token:
            self.terminal.failure("token", "Account token is required.")
            return

        if not self.state.cookie:
            self.terminal.log("fetching base session cookie from discord.com...")
            ok, msg = refresh_cookie_preserving_clearance(self.state)
            if ok:
                self.terminal.success("cookie", msg)
            else:
                self.terminal.display_header()
                self._prompt_clearance_cookie()
        else:
            self.terminal.success("auth", "Clearance/session cookie loaded from state")

        if not self.state.cookie:
            self.terminal.failure("cookie", "Cookie is required.")
            return

        self.terminal.log("loading detectable games catalog...")
        self.catalog = load_game_catalog()
        if not self.catalog:
            self.terminal.failure("catalog", "Unable to retrieve detectable games catalog.")
            return
        self.terminal.success("catalog", f"{len(self.catalog):,d} verified titles loaded")

        if not self.state.fingerprint:
            self.terminal.warning("fingerprint", "Executable fingerprint not set (optional, configurable in Option 6).")

        self.terminal.log("synchronizing analytics credentials...")
        self._renew_session()
        try:
            synchronize_credentials(self.state, self.runtime_context.encoded_properties)
        except Exception as exc:
            self.terminal.failure("auth", str(exc))
            return
        self.terminal.success("auth", "Ingestion pipeline initialized")

        time.sleep(0.4)
        self.render_main_menu()

    def _renew_session(self) -> None:
        self.runtime_context = RuntimeClientContext.initialize()
        self.fabricator = TelemetryEventFabricator(self.state, self.runtime_context)

    def _prompt_account_token(self) -> None:
        self.terminal.log("Paste your Discord account authorization token:")
        raw = input(f"  {self.terminal.COLOR_MUTED}token:{self.terminal.COLOR_RESET} ").strip()
        if not raw:
            return
        cleaned, err = clean_token(raw)
        if err:
            self.terminal.failure("token", err)
            return
        self.state.token = cleaned
        self.state.persist()
        self.terminal.success("token", "Saved to local state")

    def _prompt_clearance_cookie(self) -> None:
        self.terminal.log("Paste your cf_clearance cookie header or full 'Copy as cURL' command:")
        raw = input(f"  {self.terminal.COLOR_MUTED}cookie:{self.terminal.COLOR_RESET} ").strip()
        val = extract_cookie_header(raw)
        if val:
            self.state.cookie = val
            self.state.persist()
            self.terminal.success("cookie", "Saved to local state")

    def _reconfigure_credentials(self) -> None:
        T = self.terminal
        T.log("Update user token? [y/n]")
        if input(f"  {T.COLOR_MUTED}›{T.COLOR_RESET} ").strip().lower() in ("y", "yes"):
            self._prompt_account_token()
            self.state.fetched_at = 0

        T.log("Paste fresh cookie/cURL (or press Enter to auto-fetch base cookies):")
        raw_ck = input(f"  {T.COLOR_MUTED}cookie:{T.COLOR_RESET} ").strip()
        if raw_ck:
            extracted = extract_cookie_header(raw_ck)
            if extracted:
                self.state.cookie = extracted
                T.success("cookie", "Updated from input")
        else:
            ok, msg = refresh_cookie_preserving_clearance(self.state)
            if ok:
                T.success("cookie", msg)
            else:
                T.warning("cookie", msg)

        T.log("Refreshing analytics token from Discord...")
        try:
            self.state.fetched_at = 0
            synchronize_credentials(self.state, self.runtime_context.encoded_properties)
        except Exception as exc:
            T.failure("auth", str(exc))
            return
        self._renew_session()
        self.state.persist()
        T.success("auth", "Credentials refreshed successfully")
        time.sleep(1)

    def _ensure_runtime_readiness(self) -> bool:
        if not self.state.cookie:
            ok, _ = refresh_cookie_preserving_clearance(self.state)
            if not ok:
                self.terminal.failure("cookie", "Missing cookie. Use Option 5 to configure.")
                return False
        if self.runtime_context is None:
            self._renew_session()
        if self.state.requires_refresh:
            try:
                synchronize_credentials(self.state, self.runtime_context.encoded_properties)
            except Exception as exc:
                self.terminal.failure("auth", str(exc))
                return False
            self._renew_session()
        return bool(self.state.analytics_token)

    def run_daily_gametime_endpoint(self, headless: bool = False) -> int:
        """
        Discord now caps server-side Game Time via /science at 24h/day.
        Submits 0.5h (30m) per title across up to 48 titles (24.0h/day),
        saving daily state so consecutive daily runs stay within the cap.
        """
        T = self.terminal
        lock = RunLock()
        if not lock.acquire():
            T.failure("game time", "Another daily Game Time run is already active.")
            return 3
        try:
            if not self.state.token:
                T.failure("token", "No token saved. Run python games.py first to log in.")
                return 1
            if self.runtime_context is None:
                self._renew_session()
            T.log("refreshing session cookies & credentials...")
            refresh_cookie_preserving_clearance(self.state)
            if not self._ensure_runtime_readiness():
                return 1
            if not self.catalog:
                T.log("loading detectable games catalog...")
                self.catalog = load_game_catalog()
            if not self.catalog:
                T.failure("catalog", "Unable to retrieve detectable games catalog.")
                return 1

            progress = DailyGameTimeProgress()
            start = progress.resume_index(self.catalog)
            remaining = len(self.catalog) - start
            if remaining <= 0:
                T.success("game time", f"Every catalog title submitted once ({progress.games:,d} games, {progress.hours:,.1f}h).")
                return 0

            per_run = progress.titles_left_today()
            if per_run <= 0:
                T.success(
                    "game time",
                    f"Today's {AUTO_DAILY_HOURS:g}h daily cap is already reached ({progress.hours_today():,.2f}h). Resumes tomorrow.",
                )
                return 0

            batch_count = min(per_run, remaining)
            entries = [(start + i, self.catalog[start + i]) for i in range(batch_count)]
            T.separator()
            T.log(
                f"{T.COLOR_PRIMARY}Game Time Daily Endpoint{T.COLOR_RESET} · titles {start + 1}-{start + batch_count} of {len(self.catalog):,d} · "
                f"{AUTO_GAME_HOURS:g}h each (~{batch_count * AUTO_GAME_HOURS:,.1f}h today / {AUTO_DAILY_HOURS:g}h daily cap)"
            )
            T.log(f"{remaining:,d} titles left (~{-(-remaining // int(AUTO_DAILY_HOURS // AUTO_GAME_HOURS)):,d} daily runs)")
            T.separator()

            duration_ms = round(AUTO_GAME_HOURS * 3600 * 1000)
            done = 0
            failed = False
            for number in range(0, len(entries), DISPATCH_BATCH_LIMIT):
                chunk = entries[number:number + DISPATCH_BATCH_LIMIT]
                events = [ev for _, title in chunk for ev in self.fabricator.assemble_complete_session(title, duration_ms)]
                status = self.fabricator.post_telemetry_batch(events)
                if status != 204:
                    reason = (
                        f"[{status}] Auth/Cloudflare rejected. Refresh token/cookie via Option 5."
                        if status in (401, 403)
                        else ("network error" if status == 0 else f"HTTP {status}")
                    )
                    T.failure(f"batch {number // DISPATCH_BATCH_LIMIT + 1}", f"{reason} (stopped cleanly; next run resumes from title {chunk[0][0] + 1})")
                    failed = True
                    break
                for position, title in chunk:
                    progress.mark(position, title, AUTO_GAME_HOURS, True, save=False)
                progress.save()
                done += len(chunk)
                T.dispatched(f"batch {number // DISPATCH_BATCH_LIMIT + 1}", f"{done:,d}/{len(entries):,d} titles accepted ({done * AUTO_GAME_HOURS:,.1f}h)")
                time.sleep(NETWORK_COOLDOWN_SEC)

            hours_done = done * AUTO_GAME_HOURS
            if done:
                progress.runs += 1
                self.state.total_games_claimed += done
                self.state.total_hours_claimed += hours_done
                self.state.persist()
                T.success("completed", f"{done} title(s) submitted · {hours_done:,.2f}h added today")
            progress.last_result = f"{time.strftime('%Y-%m-%d')} {done} games, {hours_done:,.2f}h" + (", failed" if failed else "")
            progress.save()
            T.log(f"{T.COLOR_MUTED}note: discord badge progress typically syncs within 24-48h.{T.COLOR_RESET}")
            return 1 if failed else 0
        finally:
            lock.release()
            if not headless:
                T.separator()
                input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to return to menu")

    def gametime_endpoint_menu(self) -> None:
        T = self.terminal
        while True:
            T.clear_viewport()
            T.display_header()
            p = DailyGameTimeProgress()
            T.log(f"{T.COLOR_PRIMARY}Game Time · Daily 24h Endpoint Mode{T.COLOR_RESET}")
            T.log(f"{T.COLOR_MUTED}Discord patched bulk hours: servers cap Game Time at 24h/day.{T.COLOR_RESET}")
            T.log(f"{T.COLOR_MUTED}This mode paces {AUTO_GAME_HOURS:g}h/title x {int(AUTO_DAILY_HOURS // AUTO_GAME_HOURS)} titles (~{int(AUTO_DAILY_HOURS // AUTO_GAME_HOURS) * AUTO_GAME_HOURS:.2f}h/day) automatically.{T.COLOR_RESET}")
            T.separator()
            T.log(f"Progress today : {T.COLOR_PRIMARY}{p.hours_today():,.2f}h{T.COLOR_RESET} / {AUTO_DAILY_HOURS:g}h")
            T.log(f"Total tracked  : {T.COLOR_PRIMARY}{p.games:,d}{T.COLOR_RESET} games · {T.COLOR_PRIMARY}{p.hours:,.1f}h{T.COLOR_RESET} ({p.runs} runs)")
            T.separator()
            T.log(f"{T.COLOR_PRIMARY}1{T.COLOR_RESET} · Run Today's Batch Now ({p.titles_left_today()} titles left today)")
            T.log(f"{T.COLOR_PRIMARY}2{T.COLOR_RESET} · Install Daily Auto-Task (Windows Task Scheduler / Linux cron)")
            T.log(f"{T.COLOR_PRIMARY}3{T.COLOR_RESET} · Remove Daily Auto-Task")
            T.log(f"{T.COLOR_PRIMARY}4{T.COLOR_RESET} · Back to Main Menu")
            T.separator()

            sel = input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} ").strip()
            print()
            if sel == "1":
                self.run_daily_gametime_endpoint(headless=False)
                return
            if sel == "2":
                when = input(f"  {T.COLOR_MUTED}Start time HH:MM [{SCHEDULE_DEFAULT_TIME}]:{T.COLOR_RESET} ").strip() or SCHEDULE_DEFAULT_TIME
                install_daily_schedule(when)
                T.separator()
                input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to continue")
            elif sel == "3":
                remove_daily_schedule()
                T.separator()
                input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to continue")
            elif sel in ("4", "q", "back", ""):
                return
            else:
                T.warning("input", "Invalid selection.")
                time.sleep(0.5)

    def _pick_standin_titles(self) -> list[DetectableTitle]:
        T = self.terminal
        chosen: list[DetectableTitle] = []
        chosen_ids: set[str] = set()
        term = ""
        while True:
            pool = [g for g in self.catalog if g.title_id not in chosen_ids]
            if term:
                needle = term.lower()
                pool = [g for g in pool if needle in g.display_name.lower()]
            display = pool[:15]

            T.clear_viewport()
            T.display_header()
            T.log(f"{T.COLOR_PRIMARY}Select Games for Desktop Stand-Ins{T.COLOR_RESET} ({len(chosen)} picked)")
            T.separator()
            for idx, title in enumerate(display, 1):
                T.log(f"{T.COLOR_PRIMARY}{idx:2d}{T.COLOR_RESET} · {title.display_name} {T.COLOR_MUTED}({title.binary_name}){T.COLOR_RESET}")
            T.separator()
            T.log(f"{T.COLOR_MUTED}Enter number to add, 's <name>' to search, 'd' when done, or 'q' to cancel.{T.COLOR_RESET}")
            raw = input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} ").strip()
            if not raw or raw.lower() in ("q", "back"):
                return []
            if raw.lower() in ("d", "done"):
                return chosen
            if raw.lower().startswith("s "):
                term = raw[2:].strip()
                continue
            if raw.isdigit() and 1 <= int(raw) <= len(display):
                pick = display[int(raw) - 1]
                chosen.append(pick)
                chosen_ids.add(pick.title_id)
                T.success("added", pick.display_name)
                term = ""
                time.sleep(0.4)
            else:
                term = raw

    def _run_real_standins(self, titles: Sequence[DetectableTitle], hours_per_game: float) -> None:
        T = self.terminal
        hours_per_game = min(max(hours_per_game, MIN_STANDIN_HOURS), MAX_GAME_HOURS)

        plan: list[DetectableTitle] = []
        seen_exes: set[str] = set()
        for title in titles:
            key = title.binary_name.lower()
            if key in seen_exes:
                continue
            seen_exes.add(key)
            plan.append(title)

        T.display_header()
        T.log(
            f"{T.COLOR_PRIMARY}Desktop Stand-Ins{T.COLOR_RESET} · {len(plan)} title(s) · "
            f"{hours_per_game:g}h each · {len(plan) * hours_per_game:,.1f}h total"
        )
        T.separator()
        if not plan:
            T.failure("stand-ins", "No valid titles queued.")
            return

        if not _ensure_discord_desktop_ready(T):
            return

        hours_done = 0.0
        credited = 0
        stopped = False
        next_start = 0.0

        try:
            for number, title in enumerate(plan, 1):
                if stopped:
                    break
                wait = next_start - time.monotonic()
                if wait > 0:
                    T.log(f"pacing wait: {wait / 60:.1f} min (max {60 // MIN_STANDIN_MINUTES} starts/hour, Ctrl+C to stop)")
                    time.sleep(wait)

                T.log(f"{T.COLOR_PRIMARY}[{number}/{len(plan)}]{T.COLOR_RESET} Starting stand-in for {title.display_name} ({title.binary_name})...")
                running: list[StandInProcess] = []
                for exe_name, show in ((title.binary_name, True), (_folder_variant(title), False)):
                    if not exe_name:
                        continue
                    proc = StandInProcess(title.display_name, exe_name, show_window=show)
                    with ACTIVE_STAND_INS_LOCK:
                        ACTIVE_STAND_INS.append(proc)
                    try:
                        proc.start()
                        running.append(proc)
                        T.success("started", f"{exe_name} via {proc.stub} (pid={proc.proc.pid if proc.proc else '?'})")
                    except Exception as exc:
                        with ACTIVE_STAND_INS_LOCK:
                            if proc in ACTIVE_STAND_INS:
                                ACTIVE_STAND_INS.remove(proc)
                        T.warning("stand-in", f"{exe_name}: {exc}")

                if not running:
                    continue

                next_start = time.monotonic() + MIN_STANDIN_MINUTES * 60
                target_sec = hours_per_game * 3600.0
                played = 0.0
                last = time.monotonic()
                try:
                    while played < target_sec:
                        left = target_sec - played
                        alive = sum(p.alive() for p in running)
                        T.log(f"{title.display_name}: {alive}/{len(running)} process(es) alive · {left / 3600:,.2f}h remaining (Ctrl+C to stop)")
                        nap = min(30.0, max(1.0, left))
                        time.sleep(nap)
                        now = time.monotonic()
                        step, last = min(now - last, nap + 60.0), now
                        if not any(p.alive() for p in running):
                            T.warning("stand-in", f"{title.display_name}: stand-in exited unexpectedly")
                            break
                        if not _any_discord_client_running():
                            T.warning("discord", "Discord app was closed. Stopping Stand-Ins.")
                            stopped = True
                            break
                        played += step
                finally:
                    for p in running:
                        p.stop()
                        with ACTIVE_STAND_INS_LOCK:
                            if p in ACTIVE_STAND_INS:
                                ACTIVE_STAND_INS.remove(p)

                ran = min(hours_per_game, played / 3600.0)
                hours_done += ran
                if ran > 0:
                    credited += 1
                    T.success("done", f"{title.display_name} ran {ran:,.2f}h on desktop app")
        except KeyboardInterrupt:
            _cleanup_stand_ins()
            T.warning("stand-ins", "stopped early by user")

        if credited:
            self.state.total_games_claimed += credited
            self.state.total_hours_claimed += hours_done
            self.state.persist()
            T.success("completed", f"{credited} stand-in title(s) ran for {hours_done:,.2f}h total")

    def standins_menu(self) -> None:
        T = self.terminal
        while True:
            T.clear_viewport()
            T.display_header()
            T.log(f"{T.COLOR_PRIMARY}Game Time · Desktop Stand-Ins (Real Client Detection){T.COLOR_RESET}")
            T.log(f"{T.COLOR_MUTED}Runs harmless dummy .exe processes under real game filenames while Discord Desktop is open.{T.COLOR_RESET}")
            T.log(f"{T.COLOR_MUTED}Discord caps Game Time at {MAX_GAME_HOURS:g}h/day and requires >= {MIN_STANDIN_MINUTES}m per start.{T.COLOR_RESET}")
            T.separator()
            T.log(f"{T.COLOR_PRIMARY}1{T.COLOR_RESET} · Quick Run (random games, default {STANDIN_DEFAULT_GAMES} games x {STANDIN_DEFAULT_HOURS:g}h)")
            T.log(f"{T.COLOR_PRIMARY}2{T.COLOR_RESET} · Search & Pick Specific Games")
            T.log(f"{T.COLOR_PRIMARY}3{T.COLOR_RESET} · Back to Main Menu")
            T.separator()

            sel = input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} ").strip()
            print()
            if sel == "1":
                raw_cnt = input(f"  {T.COLOR_MUTED}Games count [{STANDIN_DEFAULT_GAMES}]:{T.COLOR_RESET} ").strip()
                count = int(raw_cnt) if raw_cnt.isdigit() and int(raw_cnt) > 0 else STANDIN_DEFAULT_GAMES
                raw_hrs = input(f"  {T.COLOR_MUTED}Hours per game (min {MIN_STANDIN_HOURS:.2f}, max {MAX_GAME_HOURS:g}) [{STANDIN_DEFAULT_HOURS:g}]:{T.COLOR_RESET} ").strip()
                try:
                    hrs = float(raw_hrs) if raw_hrs else STANDIN_DEFAULT_HOURS
                except ValueError:
                    hrs = STANDIN_DEFAULT_HOURS
                titles = self._filter_title_selection(min(count, len(self.catalog)), shuffle=True)
                self._run_real_standins(titles, hrs)
                T.separator()
                input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to return to menu")
                return
            if sel == "2":
                picked = self._pick_standin_titles()
                if not picked:
                    continue
                raw_hrs = input(f"  {T.COLOR_MUTED}Hours per game (min {MIN_STANDIN_HOURS:.2f}, max {MAX_GAME_HOURS:g}) [{STANDIN_DEFAULT_HOURS:g}]:{T.COLOR_RESET} ").strip()
                try:
                    hrs = float(raw_hrs) if raw_hrs else STANDIN_DEFAULT_HOURS
                except ValueError:
                    hrs = STANDIN_DEFAULT_HOURS
                self._run_real_standins(picked, hrs)
                T.separator()
                input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to return to menu")
                return
            if sel in ("3", "q", "back", ""):
                return
            T.warning("input", "Invalid selection.")
            time.sleep(0.5)

    def trigger_playtime_ingestion(self) -> None:
        """Level Game Variety (short sessions across catalog) & custom claims capped at 24h."""
        if not self._ensure_runtime_readiness():
            return
        T = self.terminal
        print()
        T.log(f"{T.COLOR_PRIMARY}Game Variety & Custom Claims{T.COLOR_RESET} ({len(self.catalog):,d} detectable games)")
        T.log(f"{T.COLOR_MUTED}Note: Discord caps per-game duration at {MAX_GAME_HOURS:g}h and daily Game Time at {AUTO_DAILY_HOURS:g}h/day.{T.COLOR_RESET}")
        T.log(f"{T.COLOR_MUTED}Recommended: enter 100+ games with {VARIETY_DEFAULT_HOURS:g}h each for Game Variety, and use Option 1/3 for Game Time.{T.COLOR_RESET}")
        print()

        raw_count = input(f"  {T.COLOR_MUTED}Target games count [all]:{T.COLOR_RESET} ").strip()
        try:
            target_count = int(raw_count) if raw_count else len(self.catalog)
        except ValueError:
            T.failure("input", "Invalid game count specified.")
            return
        target_count = min(max(1, target_count), len(self.catalog))

        raw_hours = input(f"  {T.COLOR_MUTED}Hours per game (max {MAX_GAME_HOURS:g}) [{VARIETY_DEFAULT_HOURS:g}]:{T.COLOR_RESET} ").strip()
        try:
            target_hours = float(raw_hours) if raw_hours else VARIETY_DEFAULT_HOURS
        except ValueError:
            T.failure("input", "Invalid hours specified.")
            return

        if target_hours <= 0:
            T.failure("input", "Hours per game must be greater than 0.")
            return
        if target_hours > MAX_GAME_HOURS:
            T.warning("cap", f"{target_hours:g}h exceeds Discord's {MAX_GAME_HOURS:g}h per-game cap, clamping to {MAX_GAME_HOURS:g}h.")
            target_hours = MAX_GAME_HOURS

        selected_titles = self._filter_title_selection(target_count)
        if not selected_titles:
            T.failure("catalog", "No titles selected.")
            return

        duration_ms = int(target_hours * 3600 * 1000)
        total_aggregate = len(selected_titles) * target_hours
        print()
        T.log(
            f"Submitting {T.COLOR_PRIMARY}{target_hours:g}h{T.COLOR_TEXT} across "
            f"{T.COLOR_PRIMARY}{len(selected_titles):,d}{T.COLOR_TEXT} titles ({total_aggregate:,.1f}h payload)"
        )
        if total_aggregate > AUTO_DAILY_HOURS:
            T.warning("daily cap", f"Game Variety will count all accepted titles, while Discord's server cap limits Game Time to {AUTO_DAILY_HOURS:g}h/day.")
        T.separator()

        engine = IngestionPipeline(self.fabricator, self.terminal)
        accepted = engine.execute_stream(
            selected_titles,
            lambda title: self.fabricator.assemble_complete_session(title, duration_ms),
        )

        picked = {title.title_id for title in selected_titles}
        accepted_ids = set(engine.accepted_ids)
        self.state.used_games = [gid for gid in self.state.used_games if gid not in picked or gid in accepted_ids]

        print()
        T.success("completed", f"{accepted:,d}/{len(selected_titles):,d} titles processed ({accepted * target_hours:,.1f}h sent)")
        self.state.total_games_claimed += accepted
        self.state.total_hours_claimed += accepted * target_hours
        self.state.persist()

        T.log(f"{T.COLOR_MUTED}note: discord badge progression updates every 24-48h on analytics sync.{T.COLOR_RESET}")
        T.separator()
        input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to return to menu")

    def _filter_title_selection(self, desired_amount: int, shuffle: bool = False) -> list[DetectableTitle]:
        existing_pool = {item.title_id for item in self.catalog}
        used = set(self.state.used_games)
        unprocessed = [item.title_id for item in self.catalog if item.title_id not in used]
        if shuffle:
            random.shuffle(unprocessed)
        processed = [gid for gid in self.state.used_games if gid in existing_pool]

        if len(unprocessed) >= desired_amount:
            chosen = unprocessed[:desired_amount]
        else:
            chosen = unprocessed
            if processed:
                needed = desired_amount - len(chosen)
                rotated = processed[needed:] + processed[:needed]
                chosen.extend(rotated[:needed])

        chosen_set = set(chosen)
        self.state.used_games = [gid for gid in self.state.used_games if gid not in chosen_set] + chosen
        registry = {item.title_id: item for item in self.catalog}
        return [registry[gid] for gid in chosen if gid in registry]

    def configure_executable_fingerprint(self) -> None:
        T = self.terminal
        account_id = extract_account_snowflake(self.state.token)
        if not account_id:
            T.failure("fingerprint", "Valid token required to derive user identity.")
            time.sleep(1)
            return
        if os.name != "nt":
            T.failure("fingerprint", "Fingerprint generation requires Windows OS.")
            time.sleep(1)
            return

        T.log("Generate executable fingerprint bound to account and machine.")
        T.log(f"Account Snowflake: {T.COLOR_PRIMARY}{account_id}{T.COLOR_RESET}")
        T.log("Provide an executable (.exe) path or active game Process ID (PID):")
        raw_input = input(f"  {T.COLOR_MUTED}path or PID:{T.COLOR_RESET} ").strip().strip('"')
        if not raw_input:
            T.log("Operation cancelled.")
            time.sleep(1)
            return

        target_pid = int(raw_input) if raw_input.isdigit() else 0
        target_path = "" if target_pid else raw_input
        if target_path and not Path(target_path).exists():
            T.failure("fingerprint", f"File path does not exist: {target_path}")
            time.sleep(1.5)
            return

        T.log("Generating signature via PowerShell PE analyzer...")
        try:
            signature = build_binary_signature(account_id, file_path=target_path, active_pid=target_pid)
        except Exception as exc:
            T.failure("fingerprint", str(exc))
            time.sleep(2)
            return

        self.state.fingerprint = signature
        self.state.persist()
        T.success("fingerprint", f"Assigned ({len(signature)} chars) · saved to state")
        time.sleep(1.5)

    def _discord_get(self, url: str, encoded_props: str) -> dict:
        headers = {
            "authorization": self.state.token,
            "user-agent": USER_AGENT_IDENTIFIER,
            "x-super-properties": encoded_props,
            "x-discord-locale": CLIENT_LOCALE,
        }
        status, parsed, _ = RATE_LIMITER.request_json(
            url,
            method="GET",
            headers=headers,
            token=self.state.token,
            timeout=15,
        )
        if status >= 400 or status == 0:
            raise urllib.error.HTTPError(url, status, f"HTTP {status}", hdrs=None, fp=None)
        return parsed if isinstance(parsed, dict) else {}

    def _display_live_badge_progress(self, encoded_props: str) -> None:
        T = self.terminal
        try:
            payload = self._discord_get(f"{DISCORD_USERS_API}/@me/badges", encoded_props)
            badges = payload.get("badges") or []
        except urllib.error.HTTPError as exc:
            T.log(f"{T.COLOR_MUTED}Live server badge progress unavailable (HTTP {exc.code}).{T.COLOR_RESET}")
            return
        except Exception as exc:
            T.log(f"{T.COLOR_MUTED}Live server badge progress unavailable ({exc}).{T.COLOR_RESET}")
            return

        by_id = {b.get("badge_id"): b for b in badges if isinstance(b, dict)}
        rows = [by_id[i] for i in LEVEL_BADGE_IDS if i in by_id]
        if not rows:
            return

        T.separator()
        T.log("Live Server Badge Progress (@me/badges):")
        for badge in rows:
            tiers = {t.get("key"): t for t in (badge.get("tiers") or []) if isinstance(t, dict)}
            current = (tiers.get(badge.get("current_tier")) or {}).get("name") or "none"
            info_label = badge.get("info_label") or "-"
            line = f"{badge.get('name')}: {T.COLOR_PRIMARY}{info_label}{T.COLOR_RESET} · tier {current}"
            upcoming = tiers.get(badge.get("next_tier"))
            if upcoming:
                need = (upcoming.get("requirements") or [{}])[0]
                line += f" · next {upcoming.get('name')} at {need.get('threshold')} {need.get('unit', '')}".rstrip()
            elif badge.get("current_tier"):
                line += " · highest tier"
            if badge.get("hidden"):
                line += " · hidden on profile"
            T.log(f"  {T.COLOR_PRIMARY}•{T.COLOR_RESET} {line}")

    def inspect_profile(self) -> None:
        T = self.terminal
        if not self.state.token:
            T.failure("auth", "No user token configured.")
            T.separator()
            input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to continue")
            return

        T.log("Retrieving profile & live badge progress from Discord...")
        uid = extract_account_snowflake(self.state.token)
        encoded_props = self.runtime_context.encoded_properties if self.runtime_context else ""
        if not uid:
            try:
                uid = self._discord_get(REST_IDENTITY_URL, encoded_props).get("id", "")
            except Exception:
                pass

        if not uid:
            T.failure("profile", "Unable to resolve account identity snowflake.")
            T.separator()
            input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to continue")
            return

        target_url = f"{DISCORD_USERS_API}/{uid}/profile?with_mutual_guilds=false&with_mutual_friends_count=false"
        try:
            profile_payload = self._discord_get(target_url, encoded_props)
            user_obj = profile_payload.get("user", {})
            badges_list = profile_payload.get("badges", [])
            T.separator()
            user_handle = user_obj.get("username", "Unknown")
            global_name = user_obj.get("global_name")
            display_name = f"{global_name} (@{user_handle})" if global_name else f"@{user_handle}"
            T.success("account", f"{display_name} · ID: {uid}")

            if badges_list:
                T.log(f"Equipped Profile Badges ({len(badges_list)}):")
                for badge in badges_list:
                    bid = badge.get("id", "badge")
                    desc = badge.get("description", "")
                    T.log(f"  {T.COLOR_PRIMARY}•{T.COLOR_RESET} {T.COLOR_TEXT}{bid}{T.COLOR_RESET}: {desc}")
            else:
                T.log("No public badges equipped on profile.")
            self._display_live_badge_progress(encoded_props)
        except Exception as exc:
            T.failure("profile", f"Failed to retrieve profile: {exc}")

        T.separator()
        input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} Press enter to continue")

    def render_main_menu(self) -> None:
        T = self.terminal
        while True:
            T.clear_viewport()
            T.display_header()
            p = DailyGameTimeProgress()
            T.log(f"Detectable Titles : {T.COLOR_PRIMARY}{len(self.catalog):,d}{T.COLOR_TEXT}")
            T.log(
                f"Cumulative Logged : {T.COLOR_PRIMARY}{self.state.total_games_claimed:,d}{T.COLOR_TEXT} titles · "
                f"{T.COLOR_PRIMARY}{self.state.total_hours_claimed:,.1f}h{T.COLOR_TEXT} playtime"
            )
            T.log(f"Daily Quota Today : {T.COLOR_PRIMARY}{p.hours_today():,.2f}h{T.COLOR_TEXT} / {AUTO_DAILY_HOURS:g}h endpoint cap")
            T.separator()
            T.log(f"{T.COLOR_PRIMARY}1{T.COLOR_RESET} · Level Game Time — Daily 24h Endpoint Run (Recommended)")
            T.log(f"{T.COLOR_PRIMARY}2{T.COLOR_RESET} · Inspect Discord Profile & Live Badge Progress")
            T.log(f"{T.COLOR_PRIMARY}3{T.COLOR_RESET} · Level Game Time — Desktop Stand-Ins (Real Client Detection)")
            T.log(f"{T.COLOR_PRIMARY}4{T.COLOR_RESET} · Level Game Variety & Custom Claims (Short Sessions)")
            T.log(f"{T.COLOR_PRIMARY}5{T.COLOR_RESET} · Refresh Credentials & Cookie")
            T.log(f"{T.COLOR_PRIMARY}6{T.COLOR_RESET} · Configure Executable Fingerprint")
            T.log(f"{T.COLOR_PRIMARY}7{T.COLOR_RESET} · Exit")
            T.separator()

            selection = input(f"  {T.COLOR_PRIMARY}›{T.COLOR_RESET} ").strip()
            print()
            if selection == "1":
                self.gametime_endpoint_menu()
            elif selection == "2":
                self.inspect_profile()
            elif selection == "3":
                self.standins_menu()
            elif selection == "4":
                self.trigger_playtime_ingestion()
            elif selection == "5":
                self._reconfigure_credentials()
            elif selection == "6":
                self.configure_executable_fingerprint()
            elif selection in ("7", "q", "exit", ""):
                break
            else:
                T.warning("input", "Invalid selection.")
                time.sleep(0.5)


def execute_entrypoint(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="games.py", description="Discord Badge Maximizer — Game Time & Variety")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--run", action="store_true", help="run today's 24h Game Time endpoint batch headlessly")
    mode.add_argument("--install", action="store_true", help="create daily scheduled task (Task Scheduler / cron)")
    mode.add_argument("--remove", action="store_true", help="remove daily scheduled task")
    mode.add_argument("--status", action="store_true", help="show daily Game Time progress & schedule status")
    parser.add_argument("--at", default=SCHEDULE_DEFAULT_TIME, metavar="HH:MM", help="start time for --install (default %(default)s)")
    args = parser.parse_args(argv)

    if args.install:
        return install_daily_schedule(args.at)
    if args.remove:
        return remove_daily_schedule()
    if args.status:
        return print_gametime_status()
    if args.run:
        try:
            return ApplicationController().run_daily_gametime_endpoint(headless=True)
        except KeyboardInterrupt:
            print()
            TerminalInterface().warning("exit", "Execution halted by user.")
            return 0

    try:
        ApplicationController().start()
        return 0
    except KeyboardInterrupt:
        print()
        TerminalInterface().warning("exit", "Execution halted by user.")
        return 0


if __name__ == "__main__":
    sys.exit(execute_entrypoint())
