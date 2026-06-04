# src/infrastructure/vision.py
"""IVisionSystem 实现：OpenCV 模板匹配 + HSV 检测 + 轮询等待。"""
import time
import os
from pathlib import Path
from typing import Optional, Tuple, List
import numpy as np
import cv2
import pyautogui


class OpenCVVisionSystem:
    def __init__(self, config: "IConfigProvider", window: "IWindowSystem", logger: "ILogger"):
        self._config = config
        self._window = window
        self._logger = logger
        self._templates_dir = Path(__file__).resolve().parent.parent.parent / "templates"
        self._base_templates_dir = self._templates_dir / "base"

    def screenshot_wechat_window(
        self, window_rect: Tuple[int, int, int, int]
    ) -> np.ndarray:
        left, top, w, h = window_rect
        img = pyautogui.screenshot(region=(left, top, w, h))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def screenshot_full_screen(self) -> np.ndarray:
        img = pyautogui.screenshot()
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    # === 模板管理 ===

    def _get_resolution_key(self) -> Optional[str]:
        hwnd = self._window.find_wechat_window()
        if hwnd is None:
            return None
        rect = self._window.get_window_rect(hwnd)
        if rect is None:
            return None
        return f"{rect[2]}x{rect[3]}"

    def _load_template(self, name: str) -> Optional[np.ndarray]:
        # 1. 精确分辨率模板
        res_key = self._get_resolution_key()
        if res_key:
            p = self._templates_dir / res_key / f"{name}.png"
            if p.exists():
                return self._imread_unicode(str(p))
        # 2. Base 模板
        p = self._base_templates_dir / f"{name}.png"
        if p.exists():
            return self._imread_unicode(str(p))
        return None

    def template_exists(self, name: str) -> bool:
        return self._load_template(name) is not None

    @staticmethod
    def _imread_unicode(path: str) -> Optional[np.ndarray]:
        img = cv2.imread(path)
        if img is not None:
            return img
        try:
            data = np.fromfile(path, dtype=np.uint8)
            return cv2.imdecode(data, cv2.IMREAD_COLOR)
        except Exception:
            return None

    # === 模板匹配 ===

    def find_template(
        self, name: str, threshold: float = None
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        if threshold is None:
            threshold = self._config.get("vision", "template_default_threshold")

        hwnd = self._window.find_wechat_window()
        if hwnd is None:
            return None, 0.0
        rect = self._window.get_window_rect(hwnd)
        if rect is None:
            return None, 0.0

        screen = self.screenshot_wechat_window(rect)
        template = self._load_template(name)
        if template is None:
            return None, 0.0

        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        if max_val >= threshold:
            th, tw = template.shape[:2]
            cx = rect[0] + max_loc[0] + tw // 2
            cy = rect[1] + max_loc[1] + th // 2
            self._logger.log_step(
                "find_template", "DBUG",
                f"{name} found at ({cx},{cy}) conf={max_val:.2f}"
            )
            return (cx, cy), max_val

        # Scale fallback
        base_t = self._load_template(name)
        if base_t is None:
            return None, 0.0
        return self._scale_fallback_match(name, screen, threshold, rect, base_t)

    def _scale_fallback_match(
        self, name: str, screen: np.ndarray, threshold: float,
        rect: Tuple[int, int, int, int], template: np.ndarray
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        bh, bw = template.shape[:2]
        sh, sw = screen.shape[:2]

        ref_w = self._config.get("display", "reference_resolution", "width")
        ref_h = self._config.get("display", "reference_resolution", "height")
        scale_x = sw / ref_w
        scale_y = sh / ref_h

        if 0.95 < scale_x < 1.05 and 0.95 < scale_y < 1.05:
            return None, 0.0

        new_w, new_h = max(5, int(bw * scale_x)), max(5, int(bh * scale_y))
        if new_h > sh or new_w > sw:
            return None, 0.0

        scaled = cv2.resize(template, (new_w, new_h))
        result = cv2.matchTemplate(screen, scaled, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        fb_threshold = self._config.get("vision", "template_fallback_threshold")
        if max_val >= max(threshold - 0.05, fb_threshold):
            cx = rect[0] + max_loc[0] + new_w // 2
            cy = rect[1] + max_loc[1] + new_h // 2
            return (cx, cy), max_val

        return None, 0.0

    # === HSV 检测 ===

    def find_by_hsv(self, hsv_lower, hsv_upper, constraints: dict) -> list:
        screen = self.screenshot_full_screen()
        h, w = screen.shape[:2]
        hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array(hsv_lower), np.array(hsv_upper))

        kernel = np.ones((7, 7), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        if "y_max_ratio" in constraints:
            mask[int(h * constraints["y_max_ratio"]):, :] = 0
        if "y_min_ratio" in constraints:
            mask[:int(h * constraints["y_min_ratio"]), :] = 0

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        from src.domain.models import DetectRegion

        results = []
        for c in contours:
            x, y, bw, bh = cv2.boundingRect(c)
            area = bw * bh
            aspect = bw / max(bh, 1)

            min_area = constraints.get("min_area", 0)
            max_area = constraints.get("max_area", float("inf"))
            if not (min_area <= area <= max_area):
                continue

            min_aspect = constraints.get("min_aspect", 0)
            max_aspect = constraints.get("max_aspect", float("inf"))
            if not (min_aspect <= aspect <= max_aspect):
                continue

            cx, cy = x + bw // 2, y + bh // 2
            score = min(area / float(max_area), 1.0) if max_area != float("inf") else 0.5
            results.append(DetectRegion(x=x, y=y, width=bw, height=bh, confidence=score, label="hsv_match"))

        self._logger.log_step(
            "find_by_hsv", "DBUG",
            f"found {len(results)} regions (total_contours={len(contours)})"
        )
        return results

    # === 轮询 ===

    def wait_for(
        self, name: str, timeout: float, interval: float = 0.2
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        start = time.monotonic()
        attempt = 0
        while time.monotonic() - start < timeout:
            attempt += 1
            pos, conf = self.find_template(name)
            if pos is not None:
                self._logger.log_step(
                    "wait_for", "OK",
                    f"{name} found after {time.monotonic()-start:.1f}s (attempt {attempt}, conf={conf:.2f})"
                )
                return pos, conf
            time.sleep(interval)

        self._logger.log_step(
            "wait_for", "WARN",
            f"{name} not found after {timeout}s ({attempt} attempts)"
        )
        return None, 0.0

    def wait_for_any(
        self, names: List[str], timeout: float, interval: float = 0.2
    ) -> Tuple[Optional[str], Optional[Tuple[int, int]], float]:
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            for name in names:
                pos, conf = self.find_template(name)
                if pos is not None:
                    return name, pos, conf
            time.sleep(interval)
        return None, None, 0.0

    def wait_until_gone(self, name: str, timeout: float) -> bool:
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            pos, _ = self.find_template(name)
            if pos is None:
                return True
            time.sleep(0.2)
        return False

    # === 状态检测 ===

    def detect_state(self) -> "WeChatState":
        from src.domain.models import WeChatState

        # chat_opened 优先于 search_box 判断（微信聊天窗口中也显示搜索框，
        # 但 chat_opened 是唯一的聊天窗口标识符。这是有意设计，不是 bug）
        chat_pos, chat_conf = self.find_template("chat_opened")
        if chat_pos is not None:
            return WeChatState.CHAT

        search_pos, _ = self.find_template("search_box")
        if search_pos is not None:
            return WeChatState.MAIN

        login_cfg = self._config.get_section("vision").get("hsv_login_button", {})
        regions = self.find_by_hsv(login_cfg.get("lower"), login_cfg.get("upper"), {
            "min_area": login_cfg.get("min_area", 2000),
            "max_area": login_cfg.get("max_area", 30000),
            "min_aspect": login_cfg.get("min_aspect", 1.8),
            "max_aspect": login_cfg.get("max_aspect", 8.0),
        })
        if regions:
            return WeChatState.LOGIN

        return WeChatState.UNKNOWN
