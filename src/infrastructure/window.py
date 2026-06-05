# src/infrastructure/window.py
"""IWindowSystem 实现：win32gui 窗口管理 + psutil 进程管理。"""
import time
import subprocess
from typing import Optional
import win32gui
import win32con
import win32process
import ctypes
import psutil


class Win32WindowSystem:
    def __init__(self, config: "IConfigProvider"):
        self._config = config

    # === Sensor 操作 ===

    def find_wechat_window(self) -> int | None:
        titles = self._config.get("wechat", "window_titles")

        def _enum_cb(hwnd, hwnds):
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) in titles:
                hwnds.append(hwnd)
            return True

        hwnds = []
        win32gui.EnumWindows(_enum_cb, hwnds)
        if hwnds:
            return hwnds[0]

        # 二遍：包含隐藏窗口
        def _enum_cb2(hwnd, hwnds):
            if win32gui.GetWindowText(hwnd) in titles:
                hwnds.append(hwnd)
            return True

        hwnds = []
        win32gui.EnumWindows(_enum_cb2, hwnds)
        return hwnds[0] if hwnds else None

    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            w, h = right - left, bottom - top
            if w <= 0 or h <= 0 or left < -10000 or top < -10000:
                return None
            return (left, top, w, h)
        except Exception:
            return None

    def is_wechat_running(self) -> bool:
        names = self._config.get("wechat", "process_names")
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"] in names:
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def is_window_visible(self, hwnd: int) -> bool:
        """检查指定窗口是否可见（未被隐藏或最小化到托盘）。"""
        try:
            return bool(win32gui.IsWindowVisible(hwnd))
        except Exception:
            return False

    def get_wechat_version(self) -> str | None:
        hwnd = self.find_wechat_window()
        if hwnd is None:
            return None
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc = psutil.Process(pid)
            exe_path = proc.exe()
            import win32api
            info = win32api.GetFileVersionInfo(exe_path, "\\")
            ms = info["FileVersionMS"]
            ls = info["FileVersionLS"]
            return f"{win32api.HIWORD(ms)}.{win32api.LOWORD(ms)}.{win32api.HIWORD(ls)}.{win32api.LOWORD(ls)}"
        except Exception:
            return None

    def is_foreground(self) -> bool:
        """检查微信窗口是否在前台。"""
        hwnd = self.find_wechat_window()
        if hwnd is None:
            return False
        try:
            foreground = win32gui.GetForegroundWindow()
            return foreground == hwnd
        except Exception:
            return False

    # === Effector 操作 ===

    def bring_to_front(self, hwnd: int) -> bool:
        """三层策略前台激活（必须全部实现）。"""
        try:
            # 窗口不可见时先显示（包括隐藏到托盘的情况）
            if not win32gui.IsWindowVisible(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
                time.sleep(0.1)
            # 恢复最小化
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.1)

            # Layer 1: AllowSetForegroundWindow
            try:
                ctypes.windll.user32.AllowSetForegroundWindow(2)  # ASFW_ANY
            except Exception:
                pass

            foreground = win32gui.GetForegroundWindow()
            if foreground != hwnd:
                cur_thread = ctypes.windll.kernel32.GetCurrentThreadId()
                fg_thread = (
                    ctypes.windll.user32.GetWindowThreadProcessId(foreground, 0)
                    if foreground else 0
                )

                # Layer 2: AttachThreadInput
                attached = False
                if fg_thread and fg_thread != cur_thread:
                    try:
                        attached = bool(
                            ctypes.windll.user32.AttachThreadInput(
                                cur_thread, fg_thread, True
                            )
                        )
                        if attached:
                            win32gui.SetForegroundWindow(hwnd)
                    except Exception:
                        pass
                    finally:
                        if attached:
                            try:
                                ctypes.windll.user32.AttachThreadInput(
                                    cur_thread, fg_thread, False
                                )
                            except Exception:
                                pass
                else:
                    try:
                        win32gui.SetForegroundWindow(hwnd)
                    except Exception:
                        pass

            # Layer 3: BringWindowToTop 兜底
            try:
                win32gui.BringWindowToTop(hwnd)
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001)
            except Exception:
                pass

            time.sleep(self._config.get("timing", "bring_front_delay"))
            return True
        except Exception:
            return False

    def launch_wechat(self) -> tuple[bool, str]:
        """启动微信。先尝试配置的 launch_command，再尝试备用路径列表。

        Returns:
            (success, error_message) — error_message is "" on success.
        """
        cmd = self._config.get("wechat", "launch_command")
        paths = self._config.get("wechat", "launch_paths")
        launch_wait = self._config.get("timing", "launch_wait")

        # 尝试启动命令
        try:
            subprocess.Popen(["cmd", "/c", "start", "", cmd])
            time.sleep(launch_wait)
            if self.is_wechat_running():
                return True, ""
        except FileNotFoundError:
            pass  # cmd not found by PATH
        except Exception as e:
            pass  # other unexpected error

        # 回退：尝试备用路径
        last_error = f"'{cmd}' not found and no fallback path worked"
        for path in paths:
            if not path or not path.strip():
                continue
            try:
                subprocess.Popen(["cmd", "/c", "start", "", path])
                time.sleep(launch_wait)
                if self.is_wechat_running():
                    return True, ""
            except FileNotFoundError:
                last_error = f"'{path}' not found"
            except Exception as e:
                last_error = f"failed to launch '{path}': {e}"

        return False, last_error
