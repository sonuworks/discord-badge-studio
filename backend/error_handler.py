"""Centralized backend exception capture, secret masking, HTTP error mapping, and thread hooks."""
from __future__ import annotations

import collections
import errno
import sys
import threading
import time
import traceback
from datetime import datetime
from typing import Any

_BENIGN_ERRNOS = {
    errno.EPIPE,
    errno.ECONNRESET,
    errno.ECONNABORTED,
    10053,
    10054,
}


def is_benign_disconnect(exc: BaseException | None) -> bool:
    """Return True for normal client browser socket close / broken-pipe errors."""
    if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
        return True
    if isinstance(exc, OSError) and getattr(exc, "errno", None) in _BENIGN_ERRNOS:
        return True
    return False


class BackendErrorHandler:
    """Thread-safe all-rounder error handler for HTTP routes, worker threads, and uncaught exceptions."""

    def __init__(self, max_records: int = 100) -> None:
        self._lock = threading.Lock()
        self._bus: Any = None
        self._records: collections.deque[dict[str, Any]] = collections.deque(maxlen=max_records)
        self._total_count = 0
        self._hooks_installed = False

    def bind_bus(self, bus: Any) -> None:
        self._bus = bus

    def _mask_text(self, text: str) -> str:
        if self._bus is not None and hasattr(self._bus, "_mask"):
            try:
                return str(self._bus._mask(text))
            except Exception:
                pass
        return str(text)

    def install_hooks(self, bus: Any = None) -> None:
        """Bind EventBus and install global sys/threading exception hooks."""
        if bus is not None:
            self.bind_bus(bus)
        with self._lock:
            if self._hooks_installed:
                return
            self._hooks_installed = True

        def _sys_hook(exc_type: type[BaseException], exc_val: BaseException, exc_tb: Any) -> None:
            if issubclass(exc_type, KeyboardInterrupt) or is_benign_disconnect(exc_val):
                return
            self.capture("system", "uncaught", exc_val, tb=exc_tb)

        def _thread_hook(args: Any) -> None:
            exc_type = getattr(args, "exc_type", Exception)
            exc_val = getattr(args, "exc_value", None)
            exc_tb = getattr(args, "exc_traceback", None)
            thr = getattr(args, "thread", None)
            tname = getattr(thr, "name", "worker") if thr else "worker"
            if issubclass(exc_type, (KeyboardInterrupt, SystemExit)) or is_benign_disconnect(exc_val):
                return
            if exc_val is not None:
                self.capture("system", f"thread:{tname}", exc_val, tb=exc_tb)

        sys.excepthook = _sys_hook
        if hasattr(threading, "excepthook"):
            threading.excepthook = _thread_hook

    def capture(
        self,
        category: str,
        context: str,
        exc: BaseException,
        tb: Any = None,
        emit: bool = True,
    ) -> dict[str, Any]:
        """Mask, record, and emit a structured error entry without leaking credentials."""
        msg = self._mask_text(f"{type(exc).__name__}: {exc}")
        tb_obj = tb if tb is not None else getattr(exc, "__traceback__", None)
        trace_lines = traceback.format_exception(type(exc), exc, tb_obj)
        short_trace = self._mask_text("".join(trace_lines[-4:]).strip())
        entry = {
            "ts": datetime.now().strftime("%H:%M:%S"),
            "timestamp": int(time.time()),
            "category": str(category or "system"),
            "context": str(context or "backend"),
            "error": msg,
            "trace": short_trace,
        }
        with self._lock:
            self._total_count += 1
            entry["id"] = self._total_count
            self._records.append(entry)
        if emit and self._bus is not None:
            try:
                self._bus.emit_log(category or "system", "err", context or "error", msg)
            except Exception:
                pass
        return entry

    def handle_http_exception(self, method: str, path: str, exc: BaseException) -> tuple[int, dict[str, Any]]:
        """Convert any unexpected HTTP route exception into a structured JSON status + payload."""
        if isinstance(exc, (ValueError, TypeError, KeyError)):
            status = 400
            label = f"Invalid request ({type(exc).__name__}): {exc}"
        elif isinstance(exc, PermissionError):
            status = 403
            label = f"Permission denied: {exc}"
        elif isinstance(exc, FileNotFoundError):
            status = 404
            label = f"Resource not found: {exc}"
        elif isinstance(exc, TimeoutError):
            status = 504
            label = f"Upstream request timed out: {exc}"
        else:
            status = 500
            label = f"Backend error ({type(exc).__name__}): {exc}"
        rec = self.capture("system", f"http {method} {path}", exc)
        return status, {
            "ok": False,
            "error": self._mask_text(label),
            "error_id": rec.get("id"),
        }

    def snapshot(self, limit: int = 30) -> dict[str, Any]:
        with self._lock:
            recent = list(self._records)[-max(1, int(limit)):]
            return {
                "total_errors": self._total_count,
                "recent": recent,
            }


ERROR_HANDLER = BackendErrorHandler()
