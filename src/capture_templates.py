"""
Template capture tool for WeChat automation.
Interactively guides user to capture UI element templates.

Usage:
  python capture_templates.py
      Interactive mode: guides through each needed template.

  python capture_templates.py list
      List available and missing templates for current resolution.

  python capture_templates.py capture <name>
      Capture a single named template.

The tool:
  1. Detects current WeChat window resolution
  2. Takes a screenshot of the WeChat window
  3. Opens an OpenCV window for user to drag-select the element
  4. Saves template to templates/<resolution>/<name>.png
  5. Immediately tests matching to verify

Templates needed:
  - search_box    : Main interface search box (with magnifier icon)
  - chat_opened   : Chat window identifier (contact name area)
  - login_button  : Green login button (optional, HSV fallback exists)
"""

import sys
import os
from pathlib import Path
import time

import pyautogui
import numpy as np
import cv2
import win32gui
import win32con
import ctypes

SCRIPT_DIR = Path(os.path.dirname(os.path.abspath(__file__))).parent
TEMPLATES_DIR = SCRIPT_DIR / "templates"

TEMPLATE_DEFS = {
    "search_box": {
        "description": "主界面顶部的搜索框（含放大镜图标和'搜索'文字）",
        "tip": "请框选搜索框的完整区域（包含放大镜图标+灰色文字）",
        "recommended": True,
    },
    "chat_opened": {
        "description": "聊天窗口顶部的联系人名字区域",
        "tip": "请打开任意聊天窗口，框选顶部的联系人名字/备注区域",
        "recommended": True,
    },
    "login_button": {
        "description": "登录页面的绿色'登录'按钮",
        "tip": "请退出微信重新打开到登录页面，框选绿色的登录按钮",
        "recommended": False,
    },
    "message_input": {
        "description": "聊天窗口底部的消息输入框",
        "tip": "请打开任意聊天窗口，框选底部的消息输入区域",
        "recommended": False,
        "_note": "Reserved for future use. Engine currently calculates input area position "
                 "as ~90% of window height rather than using this template.",
    },
}


def find_wechat_hwnd():
    """Find WeChat main window.
    Tries Chinese (微信), English (WeChat), and alternate (Weixin) titles."""
    hwnds = []
    wechat_titles = {"微信", "WeChat", "Weixin"}

    def cb(hwnd, hwnds):
        if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) in wechat_titles:
            hwnds.append(hwnd)
        return True

    win32gui.EnumWindows(cb, hwnds)
    # EnumWindows enumerates topmost-first; return the topmost
    return hwnds[0] if hwnds else None


def bring_wechat_front(hwnd):
    """Bring WeChat to foreground using AttachThreadInput for reliability."""
    win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
    foreground_hwnd = win32gui.GetForegroundWindow()
    if foreground_hwnd != hwnd:
        try:
            cur_thread = ctypes.windll.kernel32.GetCurrentThreadId()
            fg_thread = ctypes.windll.user32.GetWindowThreadProcessId(foreground_hwnd, 0)
            if fg_thread != cur_thread:
                ctypes.windll.user32.AttachThreadInput(cur_thread, fg_thread, True)
                win32gui.SetForegroundWindow(hwnd)
                ctypes.windll.user32.AttachThreadInput(cur_thread, fg_thread, False)
            else:
                win32gui.SetForegroundWindow(hwnd)
        except Exception:
            win32gui.SetForegroundWindow(hwnd)
    else:
        win32gui.SetForegroundWindow(hwnd)
    time.sleep(0.5)


def get_wechat_rect(hwnd):
    """Get window rect."""
    rect = win32gui.GetWindowRect(hwnd)
    return rect  # (left, top, right, bottom)


def capture_wechat_screenshot(hwnd):
    """Screenshot the WeChat window."""
    left, top, right, bottom = get_wechat_rect(hwnd)
    w, h = right - left, bottom - top
    img = pyautogui.screenshot(region=(left, top, w, h))
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR), (w, h)


def select_roi_opencv(screen_bgr, window_title="Select Region - drag then press SPACE/ENTER"):
    """Open an OpenCV window for user to drag-select a ROI.

    Returns (x, y, w, h) or None if cancelled.
    """
    # OpenCV's selectROI: drag to select, SPACE/ENTER to confirm, C to cancel
    roi = cv2.selectROI(window_title, screen_bgr, showCrosshair=True, fromCenter=False)
    cv2.destroyAllWindows()
    cv2.waitKey(1)  # Required on Windows to flush highgui window messages

    if roi[2] == 0 or roi[3] == 0:
        return None
    return roi  # (x, y, w, h)


def _imread_unicode(path):
    """OpenCV imread with Unicode path support on Windows.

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
        return cv2.imdecode(data, cv2.IMREAD_COLOR)
    except Exception:
        return None


def test_match(template_path, name, hwnd):
    """Quick test: does the template match against current WeChat window?"""
    template = _imread_unicode(str(template_path))
    if template is None:
        print(f"  [ERROR] Cannot read template: {template_path}")
        return False, 0.0

    # Screenshot current window
    screen, _ = capture_wechat_screenshot(hwnd)
    if screen is None:
        print("  [ERROR] Cannot screenshot WeChat window")
        return False, 0.0

    # Template matching
    result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
    _, max_val, _, max_loc = cv2.minMaxLoc(result)

    th, tw = template.shape[:2]
    cx, cy = max_loc[0] + tw // 2, max_loc[1] + th // 2

    print(f"  Confidence: {max_val:.3f} at ({cx}, {cy})")
    return max_val >= 0.7, max_val


def list_templates():
    """List available and missing templates for current resolution."""
    hwnd = find_wechat_hwnd()
    if hwnd is None:
        print("[ERROR] WeChat window not found. Please open WeChat first.")
        return

    _, (w, h) = capture_wechat_screenshot(hwnd)
    res_key = f"{w}x{h}"
    res_dir = TEMPLATES_DIR / res_key

    print(f"\nCurrent WeChat resolution: {res_key}")
    print(f"Templates directory: {res_dir}")
    print()

    available = []
    missing = []
    for name, info in TEMPLATE_DEFS.items():
        path = res_dir / f"{name}.png"
        base_path = TEMPLATES_DIR / "base" / f"{name}.png"

        status = ""
        if path.exists():
            status = "[EXACT]"
            available.append(name)
        elif base_path.exists():
            status = "[BASE ]"
            available.append(name)
        else:
            status = "[MISS ]"
            missing.append(name)

        tag = " (推荐)" if info["recommended"] else ""
        print(f"  {status} {name}: {info['description']}{tag}")

    if missing:
        print(f"\nMissing: {len(missing)} template(s) needed")
        print("Run: python capture_templates.py   to capture them interactively")

    return available, missing


def capture_template(name, hwnd):
    """Capture a single template interactively."""
    if name not in TEMPLATE_DEFS:
        print(f"[ERROR] Unknown template: {name}")
        print(f"Available: {', '.join(TEMPLATE_DEFS.keys())}")
        return False

    info = TEMPLATE_DEFS[name]
    print(f"\n{'='*60}")
    print(f"Capturing: {name}")
    print(f"Description: {info['description']}")
    print(f"{'='*60}")
    print(f"\n{info['tip']}")
    print("\n操作说明：")
    print("  1. 鼠标拖动框选目标区域")
    print("  2. 按 空格键/回车 确认选择")
    print("  3. 按 C 键取消")
    print("  4. 按 Esc 退出")
    print()

    input("准备好了按回车开始截图...")

    # Bring WeChat to front and screenshot
    bring_wechat_front(hwnd)
    time.sleep(0.3)

    screen, (win_w, win_h) = capture_wechat_screenshot(hwnd)
    if screen is None:
        print("[ERROR] Screenshot failed")
        return False

    # OpenCV selectROI
    roi = select_roi_opencv(screen, f"Select: {name} - {info['description']}")
    if roi is None:
        print("[CANCEL] No selection made")
        return False

    x, y, rw, rh = roi
    if rw < 3 or rh < 3:
        print("[CANCEL] Selection too small")
        return False

    # Crop and save
    template_img = screen[y : y + rh, x : x + rw]

    res_key = f"{win_w}x{win_h}"
    res_dir = TEMPLATES_DIR / res_key
    res_dir.mkdir(parents=True, exist_ok=True)

    save_path = res_dir / f"{name}.png"
    cv2.imwrite(str(save_path), template_img)
    print(f"\n[SAVED] {save_path}")
    print(f"  Size: {rw}x{rh} pixels")
    print(f"  File: {os.path.getsize(save_path)} bytes")

    # Test match
    print("\nTesting match against current window...")
    ok, conf = test_match(save_path, name, hwnd)
    if ok:
        print(f"  [PASS] Template matches! (confidence={conf:.3f})")
    else:
        print(f"  [WARN] Low confidence ({conf:.3f}). Template may need re-capture.")
        print(f"  Try adjusting the selection or make sure the WeChat window hasn't changed.")

    # Also save to base if this is the first template
    base_dir = TEMPLATES_DIR / "base"
    base_dir.mkdir(parents=True, exist_ok=True)
    base_path = base_dir / f"{name}.png"
    if not base_path.exists():
        cv2.imwrite(str(base_path), template_img)
        print(f"  [INFO] Also saved as base template: {base_path}")

    return True


def interactive_mode():
    """Interactive guided capture of all recommended templates."""
    print("\n" + "=" * 60)
    print("  WeChat Template Capture Tool")
    print("=" * 60)

    hwnd = find_wechat_hwnd()
    if hwnd is None:
        print("\n[ERROR] WeChat window not found.")
        print("Please open WeChat first, then re-run this tool.")
        return

    _, (w, h) = capture_wechat_screenshot(hwnd)
    print(f"\nDetected WeChat window: {w}x{h}")

    # Show current status
    print("\nTemplate status:")
    available, missing = list_templates()

    if not missing:
        print("\n[OK] All templates available!")
        return

    # Guide through missing templates
    print(f"\nWill now guide you through capturing {len(missing)} missing template(s).")
    print("For each template, a window will open showing the WeChat screenshot.")
    print("Drag to select the region, then press SPACE to confirm.\n")

    for name in missing:
        success = capture_template(name, hwnd)
        if not success:
            print(f"\nSkipped: {name}")
        time.sleep(0.5)

    print("\n" + "=" * 60)
    print("Capture complete! Run 'python capture_templates.py list' to verify.")
    print("=" * 60)


def main():
    if len(sys.argv) < 2:
        interactive_mode()
        return

    cmd = sys.argv[1]

    if cmd == "list":
        list_templates()
    elif cmd == "capture":
        if len(sys.argv) < 3:
            print("Usage: python capture_templates.py capture <template_name>")
            print(f"Available: {', '.join(TEMPLATE_DEFS.keys())}")
            return
        hwnd = find_wechat_hwnd()
        if hwnd is None:
            print("[ERROR] WeChat window not found")
            return
        capture_template(sys.argv[2], hwnd)
    else:
        print(f"Unknown command: {cmd}")
        print("Usage:")
        print("  python capture_templates.py              Interactive mode")
        print("  python capture_templates.py list         List templates")
        print("  python capture_templates.py capture <n>  Capture specific template")


if __name__ == "__main__":
    main()
