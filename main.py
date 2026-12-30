#!/usr/bin/env python3
"""
Discord Badge Studio - Launcher & Mode Menu
Starts the desktop GUI studio (default) or launches the standalone terminal scripts.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.server import create_server  # noqa: E402


# Minimal emerald theme matching the Discord Badge Studio UI
C_RESET = "\033[0m"
C_BOLD = "\033[1m"
C_DIM = "\033[2m"
C_GREEN = "\033[38;2;52;211;153m"
C_MINT = "\033[38;2;167;243;208m"
C_TEXT = "\033[38;2;241;245;243m"
C_MUTED = "\033[38;2;148;163;156m"
C_LINE = "\033[38;2;36;58;49m"
C_WARN = "\033[38;2;251;191;36m"
C_BG_TAG = "\033[48;2;16;64;44m\033[38;2;110;231;183m"

WIDTH = 62


def _enable_console_colors() -> None:
    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            mode = ctypes.c_uint32()
            if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                kernel32.SetConsoleMode(handle, mode.value | 0x0004)
        except Exception:
            pass


def _clear_screen() -> None:
    if sys.stdout.isatty():
        os.system("cls" if os.name == "nt" else "clear")


def _sep(char: str = "─") -> None:
    print(f"  {C_LINE}{char * WIDTH}{C_RESET}")


def _print_banner(subtitle: str) -> None:
    _clear_screen()
    print()
    _sep("━")
    print(f"  {C_GREEN}{C_BOLD}DISCORD BADGE STUDIO{C_RESET}  {C_MUTED}/ {subtitle}{C_RESET}")
    _sep("─")


def _find_chromium_app_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    for name in ("msedge", "chrome", "google-chrome", "chromium"):
        found = shutil.which(name)
        if found:
            return found
    return None


def launch_desktop_app() -> None:
    print()
    _sep("─")
    preferred_port = int(os.environ.get("STUDIO_PORT", "0") or "0")
    server, port = create_server("127.0.0.1", preferred_port)
    url = f"http://127.0.0.1:{port}/"
    print(f"  {C_GREEN}*{C_RESET} {C_TEXT}Backend running at{C_RESET} {C_MINT}{url}{C_RESET}")

    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()
    time.sleep(0.25)

    browser_bin = _find_chromium_app_browser()
    proc: subprocess.Popen | None = None
    if browser_bin:
        profile_dir = ROOT_DIR / ".studio_browser_profile"
        profile_dir.mkdir(exist_ok=True)
        try:
            proc = subprocess.Popen(
                [
                    browser_bin,
                    f"--app={url}",
                    "--window-size=1420,900",
                    f"--user-data-dir={profile_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            proc = None

    if proc is None:
        webbrowser.open(url)
        print(f"  {C_MUTED}Opened in your default browser. Press Ctrl+C to exit.{C_RESET}")
        _sep("─")
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            pass
    else:
        print(f"  {C_MUTED}Desktop app window opened. Close it or press Ctrl+C to exit.{C_RESET}")
        _sep("─")
        try:
            proc.wait()
        except KeyboardInterrupt:
            pass

    ctx = getattr(server, "ctx", None)
    if ctx:
        try:
            ctx.games.stop()
        except Exception:
            pass
        try:
            ctx.stream.stop()
        except Exception:
            pass
    server.shutdown()
    server.server_close()


def _run_module(module_name: str, label: str) -> None:
    print()
    _sep("─")
    print(f"  {C_GREEN}*{C_RESET} {C_TEXT}Launching {label}...{C_RESET}")
    _sep("─")
    try:
        subprocess.run([sys.executable, "-m", module_name], cwd=str(ROOT_DIR))
    except KeyboardInterrupt:
        print(f"\n  {C_WARN}!{C_RESET} {C_MUTED}{label} interrupted.{C_RESET}")


def terminal_menu() -> bool:
    while True:
        _print_banner("Terminal Scripts")
        print()
        print(f"    {C_GREEN}{C_BOLD}[1]{C_RESET}  {C_TEXT}{C_BOLD}Stream Script{C_RESET}")
        print(f"         {C_MUTED}Go Live voice v8, DAVE MLS & Alt Watcher CLI{C_RESET}")
        print()
        print(f"    {C_GREEN}{C_BOLD}[2]{C_RESET}  {C_TEXT}{C_BOLD}Game Script{C_RESET}")
        print(f"         {C_MUTED}Game Variety, Daily 24h & Desktop Stand-Ins CLI{C_RESET}")
        print()
        print(f"    {C_MUTED}[0]  Back to launcher menu{C_RESET}")
        print()
        _sep("─")

        try:
            choice = input(f"  {C_GREEN}>{C_RESET} Select script {C_DIM}[1/2/0]{C_RESET}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return False

        if choice == "1":
            _run_module("backend.stream", "Stream Script")
            return True
        if choice == "2":
            _run_module("backend.games", "Game Script")
            return True
        if choice in ("0", "b", "B", "back"):
            return False
        print(f"  {C_WARN}!{C_RESET} {C_MUTED}Invalid choice. Enter 1, 2, or 0.{C_RESET}")
        time.sleep(0.9)


def main() -> None:
    _enable_console_colors()

    while True:
        _print_banner("Select Mode")
        print()
        print(f"    {C_GREEN}{C_BOLD}[1]{C_RESET}  {C_TEXT}{C_BOLD}App{C_RESET}  {C_BG_TAG}{C_BOLD} RECOMMENDED {C_RESET}")
        print(f"         {C_MUTED}Full desktop studio with UI, Badge Library & HypeSquad{C_RESET}")
        print()
        print(f"    {C_GREEN}{C_BOLD}[2]{C_RESET}  {C_TEXT}{C_BOLD}Terminal{C_RESET}")
        print(f"         {C_MUTED}Run standalone Stream or Game CLI scripts{C_RESET}")
        print()
        _sep("─")
        print(f"  {C_DIM}Press ENTER for default (App){C_RESET}")
        _sep("━")

        try:
            choice = input(f"  {C_GREEN}>{C_RESET} Choice {C_DIM}[1/2]{C_RESET}: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return

        if choice == "" or choice == "1":
            launch_desktop_app()
            return
        if choice == "2":
            if terminal_menu():
                return
            continue
        print(f"  {C_WARN}!{C_RESET} {C_MUTED}Invalid choice. Press ENTER for App, or enter 1 / 2.{C_RESET}")
        time.sleep(0.9)


if __name__ == "__main__":
    main()
