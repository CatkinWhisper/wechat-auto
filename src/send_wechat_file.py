"""
send_wechat_file.py v9.0
WeChat auto file sender - vision-driven, polling-based.

Usage:
  python send_wechat_file.py <contact> <filepath>
      Send a file to a WeChat contact.

  python send_wechat_file.py <filepath>
      Send a file to default contact (文件传输助手).

Examples:
  python send_wechat_file.py "文件传输助手" "D:\\report.pdf"
  python send_wechat_file.py "张三" "D:\\photo.jpg"
  python send_wechat_file.py "D:\\report.pdf"

Improvements over v8.0:
  - Vision polling for each UI state transition
  - Detects if already in a chat and recovers (Esc)
  - State machine: ensures main interface before each operation
  - Scale fallback for template matching
  - No more green button false positives (constrained HSV)
"""

import sys
import os
from pathlib import Path

SCRIPT_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, str(SCRIPT_DIR))

from engine import WeChatEngine

DEFAULT_CONTACT = "文件传输助手"


def send_file(contact: str, filepath: str, debug: bool = False) -> bool:
    """Send a file to a WeChat contact.

    Flow:
      1. Ensure WeChat running & main interface
      2. Search for contact and open chat
      3. Paste file (CF_HDROP) and send
    """
    bot = WeChatEngine()

    if debug:
        bot.config["debug"]["save_screenshots"] = True

    success = False

    # Step 1: Ensure ready
    print("[1/3] ensuring WeChat is ready...")
    if not bot.ensure_ready():
        print("[FAILED] cannot get WeChat to main interface")
        if bot.logger is not None:
            bot.logger.print_summary()
        return False
    print("  WeChat is ready on main interface")

    # Step 2: Search contact
    print(f"[2/3] opening chat with: {contact}")
    if not bot.search_contact(contact):
        print("[FAILED] cannot open chat")
        if bot.logger is not None:
            bot.logger.print_summary()
        return False
    print("  chat opened")

    # Step 3: Send file
    print(f"[3/3] sending file: {filepath}")
    if not bot.send_file(filepath):
        print("[FAILED] cannot send file")
        if bot.logger is not None:
            bot.logger.print_summary()
        return False

    success = True
    if bot.logger is not None:
        bot.logger.print_summary()
    return success


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python send_wechat_file.py <contact> <filepath>")
        print("  python send_wechat_file.py <filepath>")
        print()
        print("Examples:")
        print('  python send_wechat_file.py "文件传输助手" "D:\\report.pdf"')
        print('  python send_wechat_file.py "D:\\report.pdf"')
        sys.exit(1)

    # Parse arguments
    if len(sys.argv) >= 3:
        contact = sys.argv[1]
        filepath = sys.argv[2]
    else:
        contact = DEFAULT_CONTACT
        filepath = sys.argv[1]

    # Validate file
    if not os.path.exists(filepath):
        print(f"[ERROR] File not found: {filepath}")
        sys.exit(1)

    print(f"Target: {contact}")
    print(f"File: {filepath}")
    print(f"File size: {os.path.getsize(filepath):,} bytes")
    print()

    success = send_file(contact, filepath)

    if success:
        print("\n[DONE] File sent successfully!")
    else:
        print("\n[FAILED] File could not be sent.")
        print("  Tips:")
        print("  1. Run 'python send_message.py detect' to check WeChat state")
        print("  2. Run 'python capture_templates.py list' to check templates")
        print("  3. If WeChat is on login page, log in manually first")
        sys.exit(1)


if __name__ == "__main__":
    main()


# === New Architecture v2 API (共存，不破坏旧代码) ===

def send_file_v2(filepath: str, contact: str, profile: str | None = None) -> bool:
    """使用新架构发送文件。与现有 send_file() 并行。"""
    from src import bootstrap
    from src.domain.operations.ensure_ready import ensure_ready
    from src.domain.operations.search_contact import search_contact

    bootstrap.enable_dpi_awareness()
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    input_sys = bootstrap.create_input(config)

    try:
        if not ensure_ready(vision, input_sys, window, config, logger):
            logger.close()
            return False
        if not search_contact(vision, input_sys, config, logger, contact):
            logger.close()
            return False
        input_sys.paste_file(filepath)
        input_sys.hotkey("ctrl", "v")
        input_sys.press_key("enter")
        logger.log_step("send_file", "OK", f"sent {filepath} to {contact}")
        logger.close()
        return True
    except Exception as e:
        logger.log_step("send_file", "FAIL", str(e))
        logger.close()
        return False
