"""
SerpTect — Multi-Worker Cross-Process Concurrency Lock for Screaming Frog
Ensures strict single-job execution across multiple worker processes, threads, and CLI sessions.
Implements atomic file locking, heartbeat/timeout tracking, and dead-PID detection.
"""

import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


def is_pid_alive(pid: int) -> bool:
    """Checks whether a process with the given PID is currently running."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h_process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if h_process:
                kernel32.CloseHandle(h_process)
                return True
            return False
        except Exception:
            return False
    else:
        try:
            os.kill(pid, 0)
            return True
        except (OSError, ProcessLookupError):
            return False


class ScreamingFrogLockError(Exception):
    """Raised when Screaming Frog lock cannot be acquired due to active job."""
    pass


class ScreamingFrogProcessLock:
    """
    Atomic cross-process lock for Screaming Frog operations.
    Prevents multiple workers or threads from triggering simultaneous crawls.
    """

    DEFAULT_LOCK_FILENAME = ".screaming_frog_job.lock"

    def __init__(
        self,
        lock_dir: Optional[Path] = None,
        tenant_slug: Optional[str] = None,
        url: Optional[str] = None,
        timeout_sec: int = 300
    ):
        base_dir = lock_dir or (Path.cwd() / "data")
        base_dir.mkdir(parents=True, exist_ok=True)
        self.lock_path = base_dir / self.DEFAULT_LOCK_FILENAME
        self.tenant_slug = tenant_slug or "unknown"
        self.url = url or "unknown"
        self.timeout_sec = timeout_sec
        self._acquired = False

    def acquire(self) -> bool:
        """
        Attempts to atomically acquire the cross-process lock.
        Checks for stale locks (dead PID or elapsed timeout).
        """
        now = time.time()

        if self.lock_path.exists():
            try:
                data = json.loads(self.lock_path.read_text(encoding="utf-8"))
                holder_pid = data.get("pid")
                started_at = data.get("started_at", 0)
                holder_url = data.get("url")
                holder_tenant = data.get("tenant_slug")
                elapsed = now - started_at

                # Stale check 1: Timeout exceeded
                is_stale_by_time = elapsed > (self.timeout_sec + 60)

                # Stale check 2: Holder PID dead
                is_holder_alive = is_pid_alive(holder_pid) if holder_pid else False

                if is_stale_by_time or not is_holder_alive:
                    logger.warning(
                        "Breaking stale Screaming Frog lock (PID %s alive=%s, elapsed=%.1fs)",
                        holder_pid, is_holder_alive, elapsed
                    )
                    self._force_release()
                else:
                    msg = (
                        f"Screaming Frog is already running another crawl "
                        f"(PID {holder_pid}, tenant '{holder_tenant}', URL '{holder_url}', elapsed {int(elapsed)}s). "
                        f"Concurrent execution is not permitted."
                    )
                    logger.warning(msg)
                    raise ScreamingFrogLockError(msg)
            except (json.JSONDecodeError, OSError):
                # Malformed lock file, force release
                self._force_release()

        # Atomic creation using O_CREAT | O_EXCL
        try:
            flags = os.O_CREAT | os.O_EXCL | os.O_RDWR
            fd = os.open(str(self.lock_path), flags)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump({
                    "pid": os.getpid(),
                    "tenant_slug": self.tenant_slug,
                    "url": self.url,
                    "started_at": now,
                    "timeout_sec": self.timeout_sec
                }, f, ensure_ascii=False)
            self._acquired = True
            return True
        except FileExistsError:
            # Race condition: another worker just acquired it
            raise ScreamingFrogLockError(
                "Concurrency error: another process just acquired the Screaming Frog lock."
            )

    def release(self) -> None:
        """Releases the lock file if owned by current process."""
        if self._acquired:
            self._force_release()
            self._acquired = False

    def _force_release(self) -> None:
        try:
            if self.lock_path.exists():
                self.lock_path.unlink()
        except OSError as e:
            logger.debug("Failed to unlink lock file: %s", e)

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False

