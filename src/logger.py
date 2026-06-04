"""
StepLogger v1.0 — Proton-VPN-style diagnostic logger for WeChat automation.

Status markers (6-char centered): STEP / OK / FAIL / WARN / INFO / DBUG
Console: INFO+ level (STEP, OK, WARN, INFO, FAIL) — DBUG is file-only
File:   ALL levels including DBUG

Writes to auto-created logs/wechat_YYYYMMDD_HHMMSS_PID.log
"""

import os
import json
import sys
import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List


class StepLogger:
    """Proton-VPN-style diagnostic logger.

    Status markers (6-char centered): STEP/OK/FAIL/WARN/INFO/DBUG
    Console: INFO+ level (STEP, OK, WARN, INFO, FAIL)
    File: ALL levels including DBUG

    Writes to auto-created logs/wechat_YYYYMMDD_HHMMSS_PID.log
    """

    # OK=28 sits between STEP(25) and WARN(30) — no more level collision
    LEVELS = {"DBUG": 10, "INFO": 20, "STEP": 25, "OK": 28, "WARN": 30, "FAIL": 40}
    MAX_STEPS = 10000

    def __init__(self, config: dict, log_dir: Optional[str] = None):
        """Initialize StepLogger from config.

        Reads config["logging"] for: enabled, log_dir, console_level,
        file_level, max_log_files.

        Args:
            config: Full engine config dict (must contain "logging" key).
            log_dir: Override log directory (optional).
        """
        log_cfg = config.get("logging", {})
        self.enabled = log_cfg.get("enabled", True)
        self._lock = threading.Lock()

        if not self.enabled:
            self._log_file = None
            self._log_dir = None
            self._log_path = None
            self._steps: List[Dict[str, str]] = []
            self._config = config
            return

        # Level mapping
        console_level_name = log_cfg.get("console_level", "INFO").upper()
        file_level_name = log_cfg.get("file_level", "DEBUG").upper()
        # Map "DEBUG" to "DBUG" for consistency with LEVELS dict
        if file_level_name == "DEBUG":
            file_level_name = "DBUG"
        if console_level_name == "DEBUG":
            console_level_name = "DBUG"

        self._console_level = self.LEVELS.get(console_level_name, self.LEVELS["INFO"])
        self._file_level = self.LEVELS.get(file_level_name, self.LEVELS["DBUG"])
        self._max_log_files = log_cfg.get("max_log_files", 10)

        # Resolve log directory
        if log_dir is not None:
            log_dir_path = Path(log_dir)
        else:
            log_dir_path = Path(log_cfg.get("log_dir", "./logs"))

        if not log_dir_path.is_absolute():
            # Resolve relative to this logger.py's directory (same as engine.py)
            log_dir_path = Path(__file__).resolve().parent.parent / log_dir_path

        self._log_dir = None
        self._log_path = None
        self._log_file = None

        # Create timestamped log file
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            pid = os.getpid()
            log_dir_path.mkdir(parents=True, exist_ok=True)
            log_filename = f"wechat_{timestamp}_{pid}.log"
            self._log_path = log_dir_path / log_filename
            self._log_file = open(str(self._log_path), "w", encoding="utf-8")
            self._log_dir = log_dir_path

            # Log rotation: keep only the newest max_log_files
            self._rotate_logs(log_dir_path)

            # Write header
            self._log_file.write(
                f"=== WeChat Auto Scripts Log ===\n"
                f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"PID: {pid}\n"
                f"================================\n\n"
            )
            self._log_file.flush()
        except Exception as e:
            print(f"[WARN] StepLogger: cannot create log file ({e}), logging disabled")
            self.enabled = False
            self._log_file = None
            self._log_dir = None
            self._log_path = None

        self._steps = []
        self._config = config

    def _rotate_logs(self, log_dir: Path) -> None:
        """Keep only the newest max_log_files, delete older ones."""
        max_files = self._max_log_files
        if max_files <= 0:
            return
        try:
            log_files = sorted(
                log_dir.glob("wechat_*.log"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            # The current file is the newest; keep it plus max_files-1 older ones
            keep_count = max_files
            for old_file in log_files[keep_count:]:
                try:
                    old_file.unlink()
                except Exception:
                    pass
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Core logging
    # ------------------------------------------------------------------

    def log_step(self, step_name: str, status: str, details: str = "") -> None:
        """Log a step with a status marker.

        Format: "[2026-06-01 14:30:22.123] [ OK  ] step_name (details)"

        Args:
            step_name: Name of the method/step that is logging.
            status: One of STEP/OK/FAIL/WARN/INFO/DBUG.
            details: Optional additional information.
        """
        status_upper = status.upper()
        if status_upper not in self.LEVELS:
            status_upper = "INFO"

        level = self.LEVELS[status_upper]
        now = datetime.now()
        timestamp = now.strftime("%Y-%m-%d %H:%M:%S.") + f"{now.microsecond // 1000:03d}"

        # Console output (INFO+ only, DBUG is suppressed)
        if self.enabled and level >= self._console_level:
            marker = status_upper.center(6)
            msg = f"[{timestamp}] [{marker}] {step_name}"
            if details:
                msg += f" ({details})"
            try:
                print(msg)
            except UnicodeEncodeError:
                # Charset fallback for Windows console
                try:
                    print(msg.encode(sys.stdout.encoding or "utf-8", errors="replace")
                          .decode(sys.stdout.encoding or "utf-8", errors="replace"))
                except Exception:
                    print(msg.encode("ascii", errors="replace").decode("ascii"))

        # File output (all levels) — thread-safe, no per-line flush (H4)
        if self.enabled and self._log_file is not None and level >= self._file_level:
            try:
                marker = status_upper.center(6)
                file_msg = f"[{timestamp}] [{marker}] {step_name}"
                if details:
                    file_msg += f" ({details})"
                with self._lock:
                    self._log_file.write(file_msg + "\n")
            except Exception:
                pass  # Never crash on file write failure

        # Track step for summary — thread-safe, capped at MAX_STEPS (H8)
        with self._lock:
            self._steps.append({
                "step_name": step_name,
                "status": status_upper,
                "details": details,
                "timestamp": timestamp,
            })
            # Cap _steps, dropping lowest-priority oldest entries first
            if len(self._steps) > self.MAX_STEPS:
                self._cap_steps()

    def _cap_steps(self) -> None:
        """Trim _steps to MAX_STEPS, dropping oldest DBUG first, then INFO, etc."""
        excess = len(self._steps) - self.MAX_STEPS
        removal_order = ["DBUG", "INFO", "STEP", "OK", "WARN", "FAIL"]
        to_remove = set()
        for remove_status in removal_order:
            if len(to_remove) >= excess:
                break
            for i, step in enumerate(self._steps):
                if step["status"] == remove_status:
                    to_remove.add(i)
                    if len(to_remove) >= excess:
                        break
        self._steps = [s for i, s in enumerate(self._steps) if i not in to_remove]

    # ------------------------------------------------------------------
    # Screenshots
    # ------------------------------------------------------------------

    def log_screenshot(self, name: str, image: "np.ndarray") -> None:
        """Save BGR numpy array as PNG in the log directory.

        Args:
            name: Filename without extension (e.g. "timeout_search_box").
            image: BGR numpy array (from cv2/numpy).
        """
        import numpy as np  # noqa: F401 — lazy import, only screenshot needs it
        if not self.enabled or self._log_dir is None:
            return
        try:
            path = str(self._log_dir / f"{name}.png")
            self._imwrite_safe(path, image)
            self.log_step("log_screenshot", "DBUG", f"saved {name}.png")
        except Exception as e:
            self.log_step("log_screenshot", "WARN",
                          f"cannot save {name}.png: {e}")

    @staticmethod
    def _imwrite_safe(path: str, image: "np.ndarray") -> bool:
        """cv2.imwrite with Unicode path fallback for Windows.

        cv2.imwrite() returns False (not exception) on Unicode paths.
        This restructured version checks the return value and falls
        through to imencode+tofile on both False return AND exception.
        """
        import cv2  # noqa: F401 — lazy import, only screenshot needs it
        success = False
        try:
            success = cv2.imwrite(path, image)
        except Exception:
            pass
        if success:
            return True
        # Fallback: imencode + tofile (handles Unicode paths where imwrite returns False)
        try:
            ext = Path(path).suffix
            ok, buf = cv2.imencode(ext, image)
            if ok:
                buf.tofile(path)
                return True
        except Exception:
            pass
        return False

    # ------------------------------------------------------------------
    # Config dump
    # ------------------------------------------------------------------

    def log_config_snapshot(self) -> None:
        """Dump full config as JSON to the log file."""
        if not self.enabled or self._log_file is None:
            return
        try:
            with self._lock:
                self._log_file.write("\n=== CONFIG SNAPSHOT ===\n")
                self._log_file.write(
                    json.dumps(self._config, indent=4, ensure_ascii=False)
                )
                self._log_file.write("\n=== END CONFIG ===\n\n")
                self._log_file.flush()
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Summary
    # ------------------------------------------------------------------

    def get_summary(self) -> Dict[str, int]:
        """Return dict with step count statistics."""
        if not self._steps:
            return {
                "total": 0, "OK": 0, "FAIL": 0,
                "WARN": 0, "INFO": 0, "STEP": 0, "DBUG": 0,
            }
        summary = {"total": len(self._steps)}
        for key in ["OK", "FAIL", "WARN", "INFO", "STEP", "DBUG"]:
            summary[key] = sum(1 for s in self._steps if s["status"] == key)
        return summary

    def print_summary(self) -> None:
        """Print a formatted summary to console."""
        s = self.get_summary()
        print()
        print("=" * 50)
        print("  StepLogger Summary")
        print("=" * 50)
        print(f"  Total steps : {s['total']}")
        print(f"  OK          : {s['OK']}")
        print(f"  FAIL        : {s['FAIL']}")
        print(f"  WARN        : {s['WARN']}")
        print(f"  INFO        : {s['INFO']}")
        print(f"  STEP        : {s['STEP']}")
        print(f"  DBUG        : {s['DBUG']}")
        if self._log_path is not None:
            print(f"  Log file    : {self._log_path}")
        elif not self.enabled:
            print("  (logging disabled)")
        print("=" * 50)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Write end marker and close the log file (thread-safe)."""
        if self._log_file is not None:
            try:
                with self._lock:
                    self._log_file.write(
                        f"\n=== LOG END: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')} ===\n"
                    )
                    self._log_file.close()
            except Exception:
                pass
            self._log_file = None

    def __del__(self):
        """Safety net: close log file on garbage collection."""
        try:
            self.close()
        except Exception:
            pass
