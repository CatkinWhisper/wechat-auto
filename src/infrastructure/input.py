"""IInputSystem 实现：pyautogui 鼠标/键盘 + win32clipboard 粘贴 + IME 处理。"""
import time
import os
import struct
import pyautogui
import win32clipboard


class PyAutoGUIInputSystem:
    def __init__(self, config: "IConfigProvider"):
        self._config = config

    def _post_click_delay(self) -> float:
        return self._config.get("timing", "post_click_delay")

    # === 鼠标 ===

    def click(self, x: int, y: int, button: str = "left") -> None:
        pyautogui.moveTo(x, y, duration=0.1)
        time.sleep(0.05)
        pyautogui.click(x, y, button=button)
        time.sleep(self._post_click_delay())

    def double_click(self, x: int, y: int) -> None:
        pyautogui.moveTo(x, y, duration=0.1)
        time.sleep(0.05)
        pyautogui.doubleClick(x, y)
        time.sleep(self._post_click_delay())

    def move_to(self, x: int, y: int, duration: float = 0.1) -> None:
        pyautogui.moveTo(x, y, duration=duration)

    # === 键盘 ===

    def press_key(self, key: str) -> None:
        pyautogui.press(key)
        time.sleep(0.1)

    def hotkey(self, *keys: str) -> None:
        pyautogui.hotkey(*keys)
        time.sleep(0.1)

    # === 剪贴板 ===

    def _open_clipboard_with_retry(self, max_attempts: int = 3) -> None:
        for attempt in range(max_attempts):
            try:
                win32clipboard.OpenClipboard()
                return
            except Exception:
                if attempt < max_attempts - 1:
                    time.sleep(0.15)
                else:
                    raise RuntimeError(
                        f"Failed to open clipboard after {max_attempts} attempts"
                    )

    def paste_text(self, text: str) -> None:
        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()
        time.sleep(0.1)

    def paste_file(self, filepath: str) -> None:
        filepath = os.path.abspath(filepath)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        offset = 20  # sizeof(DROPFILES)
        file_data = filepath.encode("utf-16-le") + b"\x00\x00\x00\x00"
        header = struct.pack("IiiII", offset, 0, 0, 0, 1)
        data = header + file_data

        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, data)
        finally:
            win32clipboard.CloseClipboard()

    # === 微信特定操作 ===

    def click_chat_input_area(
        self, window_rect: tuple[int, int, int, int]
    ) -> None:
        ratio = self._config.get("chat_input", "click_y_ratio")
        input_x = window_rect[0] + window_rect[2] // 2
        input_y = window_rect[1] + int(window_rect[3] * ratio)
        self.click(input_x, input_y)
