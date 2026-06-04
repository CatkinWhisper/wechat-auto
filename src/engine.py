"""
WeChat desktop automation engine v9.0
Vision-driven polling + multi-resolution template matching + state machine.

Core improvements over v8.0:
  - Polling wait_for() replaces blind time.sleep()
  - Multi-resolution templates with scale fallback
  - State detection before each action (main/chat/login/unknown)
  - Constrained HSV green button detection (no more false positives)
  - Esc recovery to main interface when stuck in chat window
  - Per-step debug screenshots on failure
  - JSON-configurable all parameters
  - StepLogger diagnostic logging (Proton-VPN-style)

Usage (as library):
  from engine import WeChatEngine
  bot = WeChatEngine()
  bot.ensure_ready()
  bot.search_contact("文件传输助手")
  bot.send_text("Hello")
  bot.send_file("D:/report.pdf")
"""

import subprocess
import time
import sys
import os
import json
from pathlib import Path
from typing import Optional, Tuple, Dict, Any, List

import pyautogui
import numpy as np
import cv2
import win32gui
import win32con
import win32clipboard
import ctypes
import struct

from logger import StepLogger

# === Default config (overridden by config.json) ===
DEFAULT_CONFIG = {
    "wechat": {
        "window_title": "微信",
        "process_name": "Weixin.exe",
        "launch_command": "weixin"
    },
    "matching": {
        "default_threshold": 0.7,
        "green_button_threshold": 0.6,
        "scale_fallback_threshold": 0.65,
        # Reference resolution = the WeChat window size at which base templates
        # were captured. Used for scale-fallback: templates are scaled by the
        # ratio (current_window / reference_resolution) before matching.
        "reference_resolution": {"width": 1089, "height": 764}
    },
    "timing": {
        "poll_interval": 0.2,
        "max_wait_seconds": 10,
        "post_click_delay": 0.5,
        "post_paste_delay": 1.0,
        "launch_wait_seconds": 6
    },
    "green_button": {
        "hsv_lower": [30, 80, 80],
        "hsv_upper": [90, 255, 255],
        "min_area": 2000,
        "max_area": 30000,
        "min_aspect_ratio": 1.8,
        "max_aspect_ratio": 8.0,
        "screen_region": "upper_two_thirds"
    },
    "debug": {
        "save_screenshots": False,
        "screenshot_dir": "./debug_screenshots"
    }
}

SCRIPT_DIR = Path(os.path.dirname(os.path.abspath(__file__))).parent
TEMPLATES_DIR = SCRIPT_DIR / "templates"
BASE_TEMPLATES_DIR = TEMPLATES_DIR / "base"


def _imread_unicode(path: str) -> Optional[np.ndarray]:
    """OpenCV imread with Unicode path support on Windows.

    Standard cv2.imread does not support Unicode paths on Windows.
    This uses numpy.fromfile + cv2.imdecode as a workaround.

    NOTE: cv2.imread() silently returns None for Unicode paths — it does NOT
    raise an exception. So we must check the return value, not catch.
    """
    # Try standard cv2.imread first (works for ASCII paths)
    img = cv2.imread(path)
    if img is not None:
        return img
    try:
        # Fallback: read raw bytes and decode
        data = np.fromfile(path, dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        return img
    except Exception:
        return None


class WeChatEngine:
    """Vision-driven WeChat automation engine."""

    def __init__(self, config_path: Optional[str] = None):
        self.config = self._load_config(config_path)
        self._debug_dir = None

        # Initialize diagnostic logger (NEVER crashes the engine)
        try:
            self.logger = StepLogger(self.config)
            self.logger.log_config_snapshot()
        except Exception as e:
            print(f"[WARN] StepLogger init failed: {e}, falling back to print()")
            self.logger = None

    # ==================================================================
    # Config
    # ==================================================================

    def _load_config(self, config_path: Optional[str]) -> dict:
        """Load config from JSON file, merging with defaults."""
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
        if config_path is None:
            config_path = SCRIPT_DIR / "config" / "config.json"
        if os.path.exists(config_path):
            with open(config_path, "r", encoding="utf-8") as f:
                user_cfg = json.load(f)
            self._deep_merge(cfg, user_cfg)
        return cfg

    @staticmethod
    def _deep_merge(base: dict, override: dict):
        """Recursively merge override into base."""
        for k, v in override.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                WeChatEngine._deep_merge(base[k], v)
            else:
                base[k] = v

    def _cfg(self, *keys: str) -> Any:
        """Convenient config access: self._cfg('timing', 'poll_interval')"""
        node = self.config
        for k in keys:
            try:
                node = node[k]
            except KeyError:
                path = ".".join(keys)
                available = list(node.keys()) if isinstance(node, dict) else []
                raise KeyError(
                    f"Config key '{k}' not found (full path: config.{path}). "
                    f"Available keys at this level: {available}. "
                    f"Check your config.json against config.DEFAULT_CONFIG."
                )
        return node

    # ==================================================================
    # Logging helper (falls back to print if logger unavailable)
    # ==================================================================

    def _log(self, step_name: str, status: str, details: str = "") -> None:
        """Log via StepLogger if available, otherwise print to console."""
        if self.logger is not None:
            self.logger.log_step(step_name, status, details)
        else:
            # Fallback: print with legacy format
            marker = status.upper()
            if details:
                print(f"  [{marker}] {step_name}: {details}")
            else:
                print(f"  [{marker}] {step_name}")

    # ==================================================================
    # Debug / Logging
    # ==================================================================

    def _debug_path(self, name: str) -> str:
        """Get path for debug screenshot, create dir lazily."""
        if self._debug_dir is None:
            self._debug_dir = SCRIPT_DIR / self._cfg("debug", "screenshot_dir")
            self._debug_dir.mkdir(parents=True, exist_ok=True)
        return str(self._debug_dir / name)

    def _save_debug_screenshot(self, name: str, region: Optional[Tuple[int,int,int,int]] = None):
        """Save screenshot for debugging if enabled."""
        if not self._cfg("debug", "save_screenshots"):
            return
        img = pyautogui.screenshot()
        img_cv = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        if region:
            x, y, w, h = region
            img_cv = img_cv[y:y+h, x:x+w]
        cv2.imwrite(self._debug_path(name), img_cv)

    # ==================================================================
    # Window Management
    # ==================================================================

    def _find_wechat_hwnd(self) -> Optional[int]:
        """Find WeChat main window by title.
        Tries visible windows first, then hidden ones (minimized to tray).
        Also checks alternate titles for English/International WeChat versions."""
        titles = [self._cfg("wechat", "window_title")]
        for alt in ("Weixin", "WeChat"):
            if alt not in titles:
                titles.append(alt)

        # First pass: visible windows
        for search_title in titles:
            hwnds = []
            def cb(hwnd, hwnds):
                if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) == search_title:
                    hwnds.append(hwnd)
                return True
            win32gui.EnumWindows(cb, hwnds)
            if hwnds:
                return hwnds[0]

        # Second pass: any window (even hidden/minimized), try to restore it
        for search_title in titles:
            hwnds = []
            def cb2(hwnd, hwnds):
                if win32gui.GetWindowText(hwnd) == search_title:
                    hwnds.append(hwnd)
                return True
            win32gui.EnumWindows(cb2, hwnds)
            if hwnds:
                return hwnds[0]

        return None

    def _get_wechat_rect(self) -> Optional[Tuple[int, int, int, int]]:
        """Get WeChat window rect (left, top, width, height).
        Returns None if window not found or minimized (negative coords)."""
        hwnd = self._find_wechat_hwnd()
        if hwnd is None:
            return None
        rect = win32gui.GetWindowRect(hwnd)
        left, top, right, bottom = rect
        w, h = right - left, bottom - top
        # Filter invalid rects (minimized windows report negative positions)
        if w <= 0 or h <= 0 or left < -10000 or top < -10000:
            self._log("_get_wechat_rect", "WARN",
                      "WeChat appears to be minimized (invalid window rect)")
            return None
        return (left, top, w, h)

    def bring_wechat_front(self) -> bool:
        """Bring WeChat window to foreground. Returns True on success."""
        hwnd = self._find_wechat_hwnd()
        if hwnd is None:
            self._log("bring_wechat_front", "WARN", "WeChat window not found")
            return False

        # Restore if minimized
        win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        time.sleep(0.1)

        # Strategy 1: AllowSetForegroundWindow + SetForegroundWindow
        # ASFW_ANY = 2: allow any process to set foreground (Win 10+)
        try:
            ctypes.windll.user32.AllowSetForegroundWindow(2)
        except Exception:
            pass

        # Strategy 2: AttachThreadInput + SetForegroundWindow
        foreground_hwnd = win32gui.GetForegroundWindow()
        if foreground_hwnd != hwnd:
            cur_thread = ctypes.windll.kernel32.GetCurrentThreadId()
            fg_thread = ctypes.windll.user32.GetWindowThreadProcessId(foreground_hwnd, 0) if foreground_hwnd else 0
            if fg_thread and fg_thread != cur_thread:
                attached = False
                try:
                    attached = bool(ctypes.windll.user32.AttachThreadInput(cur_thread, fg_thread, True))
                    if attached:
                        try:
                            win32gui.SetForegroundWindow(hwnd)
                        except Exception:
                            pass
                except Exception:
                    pass
                finally:
                    if attached:
                        try:
                            ctypes.windll.user32.AttachThreadInput(cur_thread, fg_thread, False)
                        except Exception:
                            pass
            else:
                try:
                    win32gui.SetForegroundWindow(hwnd)
                except Exception:
                    pass
        else:
            try:
                win32gui.SetForegroundWindow(hwnd)
            except Exception:
                pass

        # Strategy 3: BringWindowToTop + SetWindowPos as final fallback
        try:
            win32gui.BringWindowToTop(hwnd)
            # HWND_TOP = 0, SWP_NOMOVE | SWP_NOSIZE
            win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001)
        except Exception:
            pass

        time.sleep(0.3)
        return True

    def is_wechat_running(self) -> bool:
        """Check if WeChat process is running.
        Checks both the configured process name and common alternates
        (WeChat.exe for English/International versions)."""
        import psutil
        names = [self._cfg("wechat", "process_name")]
        for alt in ("WeChat.exe",):
            if alt not in names:
                names.append(alt)
        for p in psutil.process_iter():
            try:
                if p.name() in names:
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def ensure_wechat_running(self) -> bool:
        """Launch WeChat if not running. NEVER kills existing process.
        Returns True if WeChat is running after this call."""
        self._log("ensure_wechat_running", "INFO", "checking WeChat process...")
        if self.is_wechat_running():
            self._log("ensure_wechat_running", "OK", "already running")
            return True

        self._log("ensure_wechat_running", "INFO", "launching WeChat...")
        cmd = self._cfg("wechat", "launch_command")
        try:
            subprocess.Popen(["cmd", "/c", "start", "", cmd], shell=True)
            time.sleep(self._cfg("timing", "launch_wait_seconds"))
        except Exception as e:
            self._log("ensure_wechat_running", "FAIL", f"failed to launch: {e}")
            return False

        result = self.is_wechat_running()
        if result:
            self._log("ensure_wechat_running", "OK", "launched successfully")
        else:
            self._log("ensure_wechat_running", "FAIL", "launched but process not found after wait")
        return result

    # ==================================================================
    # Screenshot helpers
    # ==================================================================

    def _screenshot_wechat(self) -> np.ndarray:
        """Screenshot the WeChat window region only, or full screen as fallback."""
        rect = self._get_wechat_rect()
        if rect is None:
            # Fallback: full screen
            img = pyautogui.screenshot()
            return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        left, top, w, h = rect
        # Use full screen screenshot then crop (more reliable than window-only)
        img = pyautogui.screenshot(region=(left, top, w, h))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def _screenshot_full(self) -> np.ndarray:
        """Full screen screenshot as BGR."""
        img = pyautogui.screenshot()
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    # ==================================================================
    # Template matching (core)
    # ==================================================================

    def _get_resolution_key(self) -> Optional[str]:
        """Get current WeChat window resolution key like '1920x1080'."""
        rect = self._get_wechat_rect()
        if rect is None:
            return None
        return f"{rect[2]}x{rect[3]}"

    def _load_template(self, name: str) -> Optional[np.ndarray]:
        """Load template image by name. Tries exact resolution first, then base."""
        # 1. Exact resolution template
        res_key = self._get_resolution_key()
        if res_key:
            exact_path = TEMPLATES_DIR / res_key / f"{name}.png"
            if exact_path.exists():
                return _imread_unicode(str(exact_path))

        # 2. Base (reference) template
        base_path = BASE_TEMPLATES_DIR / f"{name}.png"
        if base_path.exists():
            return _imread_unicode(str(base_path))

        return None

    def find_template(
        self,
        name: str,
        threshold: Optional[float] = None,
        use_scale_fallback: bool = True,
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        """Find a template in the WeChat window.

        Strategy:
          1. Exact resolution template → match against WeChat window
          2. Base template scale-fallback → resize to match current window, then match

        Returns ( (x, y), confidence ) or (None, 0.0).
        Coordinates are relative to WeChat window top-left.
        """
        if threshold is None:
            threshold = self._cfg("matching", "default_threshold")

        screen = self._screenshot_wechat()

        # Reuse _load_template() for resolution-aware loading (exact, then base)
        template = self._load_template(name)

        if template is None:
            return None, 0.0

        # Cache window rect to avoid TOCTOU (window may move between screenshot and click)
        cached_rect = self._get_wechat_rect()

        # Template matching
        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        if max_val >= threshold:
            th, tw = template.shape[:2]
            cx = max_loc[0] + tw // 2
            cy = max_loc[1] + th // 2
            # Convert to screen coordinates using cached rect
            if cached_rect:
                cx += cached_rect[0]
                cy += cached_rect[1]
            return (cx, cy), max_val

        # 3. Scale fallback: resize base template to match current window proportions
        if use_scale_fallback:
            return self._scale_fallback_match(name, screen, threshold, cached_rect)

        return None, 0.0

    def _scale_fallback_match(
        self, name: str, screen: np.ndarray, threshold: float,
        cached_rect: Optional[Tuple[int, int, int, int]] = None
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        """Scale base template to match current window, then match."""
        base_path = BASE_TEMPLATES_DIR / f"{name}.png"
        if not base_path.exists():
            return None, 0.0

        base_template = _imread_unicode(str(base_path))
        base_h, base_w = base_template.shape[:2]
        screen_h, screen_w = screen.shape[:2]

        # Compute scale relative to config reference resolution
        ref_w = self._cfg("matching", "reference_resolution", "width")
        ref_h = self._cfg("matching", "reference_resolution", "height")
        scale_x = screen_w / ref_w
        scale_y = screen_h / ref_h

        new_w = max(5, int(base_w * scale_x))
        new_h = max(5, int(base_h * scale_y))

        # If scale is close to 1.0, skip (already tried above)
        if 0.95 < scale_x < 1.05 and 0.95 < scale_y < 1.05:
            return None, 0.0

        scaled = cv2.resize(base_template, (new_w, new_h))
        if scaled.shape[0] > screen_h or scaled.shape[1] > screen_w:
            return None, 0.0

        result = cv2.matchTemplate(screen, scaled, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        fb_threshold = self._cfg("matching", "scale_fallback_threshold")
        if max_val >= max(threshold - 0.05, fb_threshold):
            cx = max_loc[0] + new_w // 2
            cy = max_loc[1] + new_h // 2
            # Use cached rect if available, otherwise fetch fresh
            rect = cached_rect if cached_rect is not None else self._get_wechat_rect()
            if rect:
                cx += rect[0]
                cy += rect[1]
            return (cx, cy), max_val

        return None, 0.0

    def template_exists(self, name: str) -> bool:
        """Check if a template exists (exact resolution or base)."""
        return self._load_template(name) is not None

    # ==================================================================
    # Vision polling (the Noki pattern)
    # ==================================================================

    def wait_for(
        self,
        name: str,
        timeout: Optional[float] = None,
        interval: Optional[float] = None,
        threshold: Optional[float] = None,
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        """Poll until template is found or timeout.

        Returns ( (x, y), confidence ) or (None, 0.0) on timeout.
        """
        if timeout is None:
            timeout = self._cfg("timing", "max_wait_seconds")
        if interval is None:
            interval = self._cfg("timing", "poll_interval")

        start = time.monotonic()
        attempt = 0

        while time.monotonic() - start < timeout:
            attempt += 1
            pos, conf = self.find_template(name, threshold=threshold)
            if pos is not None:
                self._log("wait_for", "OK",
                          f"{name} found at {pos} after {time.monotonic()-start:.1f}s "
                          f"(conf={conf:.2f}, attempt {attempt})")
                return pos, conf

            time.sleep(interval)

        self._log("wait_for", "WARN",
                  f"{name} not found after {timeout}s ({attempt} attempts)")

        # Take screenshot and log it on timeout
        try:
            img = self._screenshot_full()
            self.logger.log_screenshot(f"timeout_{name}", img)
        except Exception:
            pass

        self._save_debug_screenshot(f"timeout_{name}.png")
        return None, 0.0

    def wait_for_any(
        self,
        names: List[str],
        timeout: Optional[float] = None,
        interval: Optional[float] = None,
    ) -> Tuple[Optional[str], Optional[Tuple[int, int]], float]:
        """Poll until any of the named templates is found.

        Returns (template_name, (x, y), confidence) or (None, None, 0.0).
        """
        if timeout is None:
            timeout = self._cfg("timing", "max_wait_seconds")
        if interval is None:
            interval = self._cfg("timing", "poll_interval")

        start = time.monotonic()
        while time.monotonic() - start < timeout:
            for name in names:
                pos, conf = self.find_template(name)
                if pos is not None:
                    self._log("wait_for_any", "OK",
                              f"{name} found at {pos} (conf={conf:.2f})")
                    return name, pos, conf
            time.sleep(interval)

        self._log("wait_for_any", "WARN",
                  f"none of {names} found after {timeout}s")
        return None, None, 0.0

    def wait_until_gone(
        self,
        name: str,
        timeout: Optional[float] = None,
        interval: Optional[float] = None,
    ) -> bool:
        """Poll until a template is no longer visible. Returns True if gone."""
        if timeout is None:
            timeout = self._cfg("timing", "max_wait_seconds")
        if interval is None:
            interval = self._cfg("timing", "poll_interval")

        start = time.monotonic()
        while time.monotonic() - start < timeout:
            pos, _ = self.find_template(name)
            if pos is None:
                return True
            time.sleep(interval)

        return False

    # ==================================================================
    # Green button detection (improved HSV with constraints)
    # ==================================================================

    def find_green_button(self) -> Optional[Tuple[int, int]]:
        """Find the green login button using constrained HSV color detection.

        Constraints applied (to eliminate false positives):
          - Area: cfg.green_button.min_area ~ max_area
          - Aspect ratio: 1.8 ~ 8.0 (wide button)
          - Screen region: only upper_two_thirds (not chat list at bottom)
          - Position scoring: favor center-screen detections
        """
        cfg = self._cfg("green_button")
        screen = self._screenshot_full()
        h, w = screen.shape[:2]

        # Convert to HSV
        hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
        lower = np.array(cfg["hsv_lower"])
        upper = np.array(cfg["hsv_upper"])
        mask = cv2.inRange(hsv, lower, upper)

        # Morphological cleanup
        kernel = np.ones((7, 7), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        # Region constraint: only upper two-thirds
        region_limit = h
        if cfg["screen_region"] == "upper_two_thirds":
            region_limit = h * 2 // 3
        elif cfg["screen_region"] == "upper_half":
            region_limit = h // 2
        mask[region_limit:, :] = 0

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        best, best_score = None, 0.0
        for c in contours:
            x, y, bw, bh = cv2.boundingRect(c)
            area = bw * bh
            aspect = bw / max(bh, 1)

            # Area constraint
            if not (cfg["min_area"] <= area <= cfg["max_area"]):
                continue

            # Aspect ratio constraint
            if not (cfg["min_aspect_ratio"] <= aspect <= cfg["max_aspect_ratio"]):
                continue

            # Score: prefer center of screen, large area
            cx, cy = x + bw / 2, y + bh / 2
            sx = 1.0 - abs(cx - w / 2) / (w / 2)
            sy = 1.0 - abs(cy - h / 2) / (h / 2)
            sz = min(area / float(cfg["max_area"]), 1.0)
            score = sx * 0.3 + sy * 0.2 + sz * 0.5

            if score > best_score:
                best_score = score
                best = (int(cx), int(cy))

        if best:
            self._log("find_green_button", "OK",
                      f"green button at {best} (score={best_score:.2f})")
        return best

    # ==================================================================
    # State detection
    # ==================================================================

    def detect_state(self) -> str:
        """Detect current WeChat state.

        Returns one of:
          'main'   - main interface (search box visible, no chat opened)
          'chat'   - inside a chat window (search box + chat_opened both visible)
          'login'  - login page (green button visible)
          'unknown' - can't determine
        """
        self.bring_wechat_front()

        search_pos, search_conf = self.find_template("search_box")
        chat_pos, chat_conf = self.find_template("chat_opened")

        # Chat window: WeChat keeps search box visible even in chat,
        # so we check chat_opened first to distinguish from main interface.
        if chat_pos is not None:
            return "chat"

        if search_pos is not None:
            return "main"

        green_pos = self.find_green_button()
        if green_pos is not None:
            return "login"

        return "unknown"

    # ==================================================================
    # Recovery
    # ==================================================================

    def _return_to_main_from_chat(self) -> bool:
        """Click the search box in the left panel to return to main interface.

        In WeChat, the left panel (contact list + search box) is always visible
        even when a chat is open on the right. Clicking the search box transitions
        focus back to the main interface context.

        Uses a lower template matching threshold (0.55) because the search box
        appears slightly different when a chat is open (left panel is narrower).

        Returns True if search box was found and clicked.
        """
        # Use a relaxed threshold — the search box in chat mode looks slightly
        # different than on the main interface (narrower left panel).
        search_pos, conf = self.find_template("search_box", threshold=0.55)
        if search_pos is not None:
            self._log("_return_to_main_from_chat", "OK",
                      f"search box found at {search_pos} (conf={conf:.2f}), clicking")
            self._click(search_pos)
            time.sleep(0.5)
            return True

        self._log("_return_to_main_from_chat", "WARN",
                  "search box not found even with relaxed threshold")
        return False

    def ensure_main_interface(self, max_attempts: int = 3) -> bool:
        """Try to get back to WeChat main interface.

        Strategy:
          1. If in chat → click back button (← top-left) to return to main
          2. If on login → click green button
          3. If unknown → re-focus and re-detect
        """
        self._log("ensure_main_interface", "INFO", "ensuring main interface...")
        for i in range(max_attempts):
            state = self.detect_state()
            self._log("ensure_main_interface", "INFO",
                      f"attempt {i+1}: state={state}")

            if state == "main":
                return True

            if state == "login":
                green_pos = self.find_green_button()
                if green_pos:
                    self._click(green_pos)
                    time.sleep(3)
                    continue
                else:
                    self._log("ensure_main_interface", "WARN",
                              "login page but no green button visible - may need QR scan")
                    continue

            if state == "chat":
                # Click back button to return to main contact list
                self._return_to_main_from_chat()
                continue

            if state == "unknown":
                self._log("ensure_main_interface", "INFO",
                          "re-focusing WeChat to locate search box...")
                self.bring_wechat_front()
                time.sleep(0.5)

        state = self.detect_state()
        return state == "main"

    # ==================================================================
    # Low-level actions
    # ==================================================================

    def _click(self, pos: Tuple[int, int], delay: Optional[float] = None):
        """Click at screen coordinates."""
        if delay is None:
            delay = self._cfg("timing", "post_click_delay")
        self._log("_click", "DBUG", f"click at ({pos[0]}, {pos[1]})")
        pyautogui.moveTo(pos[0], pos[1], duration=0.1)
        time.sleep(0.1)
        pyautogui.click(pos[0], pos[1])
        time.sleep(delay)

    def _open_clipboard_with_retry(self, max_attempts: int = 3, delay: float = 0.15) -> None:
        """Open clipboard with retry to handle contention (e.g. another app locking it)."""
        for attempt in range(max_attempts):
            try:
                win32clipboard.OpenClipboard()
                return
            except Exception as e:
                if attempt < max_attempts - 1:
                    self._log("_open_clipboard_with_retry", "WARN",
                              f"OpenClipboard attempt {attempt+1} failed: {e}, retrying...")
                    time.sleep(delay)
                else:
                    raise RuntimeError(
                        f"Failed to open clipboard after {max_attempts} attempts: {e}. "
                        f"Another application may be holding the clipboard lock."
                    ) from e

    def paste_text(self, text: str):
        """Copy text to clipboard (CF_UNICODETEXT) for reliable Chinese support."""
        self._log("paste_text", "DBUG", f"copying to clipboard: {text[:50]}...")
        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()
        time.sleep(0.1)

    def paste_file(self, filepath: str):
        """Copy file to clipboard in CF_HDROP format."""
        filepath = os.path.abspath(filepath)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        offset = 20  # sizeof(DROPFILES) = pFiles(4) + pt(8) + fNC(4) + fWide(4)
        file_data = filepath.encode("utf-16-le") + b"\x00\x00\x00\x00"  # double null-terminated
        header = struct.pack("IiiII", offset, 0, 0, 0, 1)
        data = header + file_data

        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, data)
            self._log("paste_file", "OK", f"file copied to clipboard: {filepath}")
        finally:
            win32clipboard.CloseClipboard()

    def _paste_and_send(self):
        """Ctrl+V then Enter to paste and send."""
        self._log("_paste_and_send", "DBUG", "Ctrl+V + Enter")
        # Attempt to disable IME by tapping Shift.
        # NOTE: This is unreliable — some IMEs ignore a single Shift tap (especially
        #   Sogou, Microsoft Pinyin in Chinese mode). If pasted text is garbled or
        #   IME composition window appears, configure your IME to default to English
        #   mode, or use Ctrl+Space / Win+Space to switch before running the script.
        pyautogui.press("shift")
        time.sleep(0.1)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(self._cfg("timing", "post_paste_delay"))
        pyautogui.press("enter")
        time.sleep(0.3)

    # ==================================================================
    # High-level operations
    # ==================================================================

    def ensure_ready(self) -> bool:
        """Full pipeline: launch → login → main interface. Returns True if ready."""
        # Step 1: Launch if needed
        self._log("ensure_ready", "STEP", "[1/3] ensuring WeChat is running...")
        if not self.ensure_wechat_running():
            self._log("ensure_ready", "FAIL", "cannot start WeChat")
            return False

        # Step 2: Login if needed
        self._log("ensure_ready", "STEP", "[2/3] checking login state...")
        state = self.detect_state()  # detect_state() internally calls bring_wechat_front()

        if state == "main":
            self._log("ensure_ready", "OK", "already logged in")
        elif state == "login":
            green_pos = self.find_green_button()
            if green_pos:
                self._log("ensure_ready", "INFO", "clicking green login button...")
                self._click(green_pos)
                self._log("ensure_ready", "INFO",
                          "waiting for login (polling for search box, up to 30s)...")
                search_pos, _ = self.wait_for("search_box", timeout=30, interval=0.5)
                if search_pos is None:
                    self._log("ensure_ready", "FAIL",
                              "login may have failed - search box did not appear")
                    print("  This could mean: QR code scan needed, network issue, or WeChat update dialog")
                    return False
                self._log("ensure_ready", "OK", "login successful!")
            else:
                self._log("ensure_ready", "FAIL",
                          "login page detected but no green button found")
                print("  WeChat may be showing a QR code - please scan with your phone")
                print("  Or the login button color/style has changed - try running:")
                print("    python capture_templates.py capture login_button")
                return False
        elif state == "chat":
            self._log("ensure_ready", "INFO",
                      "inside a chat, clicking search box in left panel...")
            if self._return_to_main_from_chat():
                # Search box clicked and focused — we're ready to search even
                # though the chat is still visible on the right side.
                self._log("ensure_ready", "OK",
                          "search box focused, ready to proceed")
                return True
            else:
                self._log("ensure_ready", "WARN",
                          "could not focus search box from chat")
            time.sleep(0.3)

        # Step 3: Confirm main interface
        self._log("ensure_ready", "STEP", "[3/3] confirming main interface...")
        return self.ensure_main_interface()

    def _click_search_result_by_green_icon(self) -> bool:
        """Find the distinctive green icon in search dropdown and click its row.

        Special contacts (文件传输助手) have a ~45x45 green icon in the search
        dropdown — distinct from regular contacts' small green dots (~30x13).
        This method screenshots the current screen, finds the squarish green
        region, and clicks to the right of it (where the text label is).

        Position-independent: uses full-screen HSV color detection (not fixed
        coordinates), so it works regardless of WeChat window position.
        Click offset is proportional to icon size for DPI-adaptive behavior.

        Returns True if a matching icon was found and clicked.
        """
        screen = self._screenshot_full()
        h, w = screen.shape[:2]

        hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
        lower = np.array(self._cfg("green_button", "hsv_lower"))
        upper = np.array(self._cfg("green_button", "hsv_upper"))
        mask = cv2.inRange(hsv, lower, upper)

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        total_contours = len(contours)

        best = None
        area_pass = aspect_pass = y_pass = 0
        for c in contours:
            x, y, bw, bh = cv2.boundingRect(c)
            area = bw * bh
            # Target: squarish green icon.
            # Area range 1000-12000 covers 100%-250% DPI scaling
            # (45x45 base = 2025; at 250% DPI = 112.5x112.5 ≈ 12656).
            if 1000 < area < 12000:
                area_pass += 1
                aspect = bw / max(bh, 1)
                # Tight aspect ratio: target is a square icon (aspect ≈ 1.0)
                if 0.7 < aspect < 1.4:
                    aspect_pass += 1
                    # Only filter by y upper bound to exclude chat sidebar green elements
                    # (contact list at the bottom of the screen).
                    # Lower bound uses dynamic threshold (5% of screen height) instead
                    # of a hardcoded pixel value, so it works at any window position.
                    if h * 0.05 < y < h * 0.85:
                        y_pass += 1
                        cx, cy = x + bw // 2, y + bh // 2
                        # Score: prefer larger and more squarish
                        score = area * (1.0 - abs(1.0 - aspect) * 0.5)
                        if best is None or score > best[0]:
                            best = (score, x, y, bw, bh, cx, cy)

        if best is not None:
            _, x, y, bw, bh, cx, cy = best
            # Click to the right of the icon, offset proportional to icon size
            # (DPI-adaptive: 45px icon → ~35px offset at 100% scaling)
            click_x = x + bw + int(bw * 0.78)
            click_y = cy
            self._log("_click_search_result_by_green_icon", "OK",
                      f"green icon at ({cx},{cy}) {bw}x{bh}, clicking ({click_x},{click_y})")
            pyautogui.moveTo(click_x, click_y, duration=0.1)
            pyautogui.click(click_x, click_y)
            time.sleep(0.5)
            return True

        # Diagnostic logging on failure (H4 fix)
        self._log("_click_search_result_by_green_icon", "WARN",
                  f"no matching green icon found "
                  f"(total_contours={total_contours}, area_pass={area_pass}, "
                  f"aspect_pass={aspect_pass}, y_pass={y_pass})")
        return False

    def _select_first_dropdown_result(self) -> None:
        """Press DOWN then Enter to select and open the first search dropdown result.

        This works for regular contacts where the first result is the correct one.
        Does NOT work for special contacts like 文件传输助手 — those need to be
        clicked via _click_search_result_by_green_icon() instead.
        """
        self._log("_select_first_dropdown_result", "INFO",
                  "pressing DOWN to select first dropdown result...")
        pyautogui.press("down")
        time.sleep(0.2)
        pyautogui.press("enter")
        time.sleep(0.8)

    def search_contact(self, contact: str, timeout: Optional[float] = None) -> bool:
        """Search for a contact and open the chat. Returns True on success.

        Flow:
          1. Find and click search box
          2. Paste contact name → DOWN to select first dropdown result → Enter
          3. If chat_opened template exists, verify it; otherwise assume success
          4. Fallback: if DOWN+Enter didn't work, try clicking green icon in dropdown
        """
        if timeout is None:
            timeout = self._cfg("timing", "max_wait_seconds")

        # Find and click search box
        self._log("search_contact", "INFO", f"searching for contact: {contact}")
        search_pos, _ = self.wait_for("search_box", timeout=timeout)
        if search_pos is None:
            self._log("search_contact", "FAIL", "search box not found")
            return False

        self._click(search_pos)
        pyautogui.press("shift")  # attempt to disable IME
        time.sleep(0.1)

        # Clear any existing text in search box, then paste contact name
        try:
            self.paste_text(contact)
            pyautogui.hotkey("ctrl", "a")  # select all (clear previous search)
            time.sleep(0.1)
            pyautogui.hotkey("ctrl", "v")  # paste contact name
            time.sleep(0.6)  # Wait for search dropdown to appear
        except Exception as e:
            self._log("search_contact", "FAIL",
                      f"clipboard/paste failed during search: {e}")
            return False

        # Open the search result.
        # Strategy (ordered by reliability):
        #   1. Green icon detection: special contacts like 文件传输助手 have a
        #      distinctive ~45x45 green icon in the dropdown. Find it and click
        #      its row. This is the ONLY reliable way to open these contacts.
        #   2. DOWN+Enter: for regular contacts, the first dropdown result is
        #      usually the correct one. DOWN selects it, Enter opens it.
        opened = False
        if self._click_search_result_by_green_icon():
            opened = True
            self._log("search_contact", "INFO",
                      "opened via green icon click")
        else:
            self._select_first_dropdown_result()
            opened = True
            self._log("search_contact", "INFO",
                      "opened via DOWN+Enter")

        # Wait for chat to open and verify
        if self.template_exists("chat_opened"):
            chat_pos, chat_conf = self.wait_for("chat_opened", timeout=3)
            if chat_pos is not None:
                self._click_chat_input_area()
                return True
            else:
                self._log("search_contact", "FAIL",
                          "chat_opened not detected - contact may not exist or WeChat UI changed")
                print(f"  Verify the contact name: '{contact}'")
                print(f"  Tip: collect chat_opened template with:")
                print(f"    python capture_templates.py capture chat_opened")
                return False
        else:
            # No chat_opened template available - assume chat opened successfully
            self._log("search_contact", "INFO",
                      "no chat_opened template, assuming chat opened successfully")
            time.sleep(1.0)
            self._click_chat_input_area()
            return True

    def _click_chat_input_area(self):
        """Click near the bottom-center of WeChat window (the message input area)."""
        rect = self._get_wechat_rect()
        if rect is not None:
            input_x = rect[0] + rect[2] // 2       # center horizontally
            input_y = rect[1] + int(rect[3] * 0.9)  # ~90% down = input area
            pyautogui.click(input_x, input_y)
            time.sleep(0.3)

    def send_text(self, message: str) -> bool:
        """Send a text message in the current chat window."""
        self._log("send_text", "INFO", f"sending text: {message[:50]}...")
        try:
            self.paste_text(message)
            self._paste_and_send()
            self._log("send_text", "OK", "sent!")
            return True
        except Exception as e:
            self._log("send_text", "FAIL", f"failed to send text: {e}")
            return False

    def send_file(self, filepath: str) -> bool:
        """Send a file in the current chat window."""
        self._log("send_file", "INFO", f"sending file: {filepath}")
        try:
            self.paste_file(filepath)
            self._paste_and_send()
            self._log("send_file", "OK", "sent!")
            return True
        except Exception as e:
            self._log("send_file", "FAIL", f"failed to send file: {e}")
            return False

    def send_message_full_flow(self, contact: str, message: str) -> bool:
        """Complete flow: ensure ready → search contact → send text."""
        if not self.ensure_ready():
            return False
        if not self.search_contact(contact):
            return False
        return self.send_text(message)

    def send_file_full_flow(self, contact: str, filepath: str) -> bool:
        """Complete flow: ensure ready → search contact → send file."""
        if not self.ensure_ready():
            return False
        if not self.search_contact(contact):
            return False
        return self.send_file(filepath)


# ==================================================================
# Quick test
# ==================================================================
if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "detect"

    bot = WeChatEngine()

    if mode == "detect":
        print("=== State Detection ===")
        bot.bring_wechat_front()
        state = bot.detect_state()
        bot._log("main:detect", "INFO", f"current state: {state}")

        print("\n=== Search Box ===")
        pos, conf = bot.find_template("search_box")
        bot._log("main:detect", "INFO",
                 f"search_box position: {pos}, confidence: {conf:.2f}")

        print("\n=== Green Button ===")
        green_pos = bot.find_green_button()
        bot._log("main:detect", "INFO",
                 f"green_button position: {green_pos}")

        print("\n=== Resolution ===")
        bot._log("main:detect", "INFO",
                 f"resolution key: {bot._get_resolution_key()}")
        bot._log("main:detect", "INFO",
                 f"search_box template exists: {bot.template_exists('search_box')}")
        bot._log("main:detect", "INFO",
                 f"login_button template exists: {bot.template_exists('login_button')}")

    elif mode == "test_paste":
        bot.bring_wechat_front()
        bot.paste_text("测试中文粘贴 Test Chinese Paste")
        pyautogui.hotkey("ctrl", "v")

    else:
        print(f"Unknown mode: {mode}")
        print("Available: detect, test_paste")

    if bot.logger is not None:
        bot.logger.print_summary()
