"""
send_message.py v9.0
WeChat auto message sender - vision-driven, polling-based.

Usage:
  python send_message.py <message>
      Send to default contact (文件传输助手)

  python send_message.py <contact> <message>
      Send to specific contact

  python send_message.py detect
      Debug: show current state and template status

Improvements over v8.0:
  - Vision polling instead of blind sleep
  - State detection before each action
  - Esc recovery when stuck in chat window
  - Multi-resolution template matching with scale fallback
  - JSON-configurable all parameters
  - Debug screenshots on failure
"""

import sys
import os
from pathlib import Path

# Add script directory to path for engine import
SCRIPT_DIR = Path(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, str(SCRIPT_DIR))

from engine import WeChatEngine

DEFAULT_CONTACT = "文件传输助手"


def send_message(contact: str, message: str, debug: bool = False) -> bool:
    """Send a text message to a WeChat contact.

    Full flow: ensure ready -> search contact -> send text.
    Each step uses vision polling to confirm the UI state.
    """
    bot = WeChatEngine()

    if debug:
        bot.config["debug"]["save_screenshots"] = True

    result = bot.send_message_full_flow(contact, message)
    if bot.logger is not None:
        bot.logger.print_summary()
    return result


def detect_mode():
    """Debug mode: show current WeChat state and template information."""
    bot = WeChatEngine()

    print("=" * 60)
    print("  WeChat Engine Detection Report")
    print("=" * 60)

    # Window info
    print("\n--- Window ---")
    bot.bring_wechat_front()
    rect = bot._get_wechat_rect()
    if rect:
        print(f"  Position: ({rect[0]}, {rect[1]})")
        print(f"  Size: {rect[2]}x{rect[3]}")
        print(f"  Resolution key: {bot._get_resolution_key()}")
    else:
        print("  WeChat window NOT FOUND")

    # Process
    print("\n--- Process ---")
    print(f"  Running: {bot.is_wechat_running()}")

    # State
    print("\n--- State ---")
    state = bot.detect_state()
    print(f"  Detected: {state}")

    # Templates
    print("\n--- Templates ---")
    templates_to_check = ["search_box", "login_button", "chat_opened"]
    for name in templates_to_check:
        exists = bot.template_exists(name)
        pos, conf = bot.find_template(name)
        status = f"FOUND at {pos} conf={conf:.2f}" if pos else "NOT FOUND"
        print(f"  {name}: {status} (file={'YES' if exists else 'NO'})")

    # Green button (HSV)
    print("\n--- Green Button (HSV) ---")
    green_pos = bot.find_green_button()
    print(f"  Position: {green_pos}")

    print("\n--- Suggested Actions ---")
    if not bot.template_exists("search_box"):
        print("  [!] Run 'python capture_templates.py' to capture templates")
    if state == "unknown":
        print("  [!] State is unknown - templates may be missing or WeChat UI changed")
    if state == "main":
        print("  [OK] Ready to send messages!")

    if bot.logger is not None:
        bot.logger.print_summary()


def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python send_message.py <message>")
        print("  python send_message.py <contact> <message>")
        print("  python send_message.py detect")
        sys.exit(1)

    mode = sys.argv[1]

    if mode == "detect":
        detect_mode()
        return

    # Parse arguments: argv[0]=script, argv[1..n]=args
    # Mode 1: python send_message.py <message>              (2 args)
    # Mode 2: python send_message.py <contact> <message>    (3 args)
    if len(sys.argv) == 3:
        # Mode 2: explicit contact + message
        contact = sys.argv[1]
        message = sys.argv[2]
    elif len(sys.argv) == 2:
        # Mode 1: just message, use default contact
        contact = DEFAULT_CONTACT
        message = sys.argv[1]
    else:
        print("[ERROR] Usage: python send_message.py <message>")
        print("       python send_message.py <contact> <message>")
        sys.exit(1)

    print(f"Target: {contact}")
    print(f"Message: {message[:80]}{'...' if len(message) > 80 else ''}")
    print()

    success = send_message(contact, message)

    if success:
        print("\n[DONE] Message sent successfully!")
    else:
        print("\n[FAILED] Message could not be sent.")
        print("  Tips:")
        print("  1. Run 'python send_message.py detect' to check state")
        print("  2. Run 'python capture_templates.py list' to check templates")
        print("  3. Enable debug screenshots in config.json for detailed logs")
        sys.exit(1)


if __name__ == "__main__":
    main()


# === New Architecture v2 API (共存，不破坏旧代码) ===

def send_message_v2(contact: str, message: str, profile: str | None = None) -> bool:
    """使用新架构发送消息。与现有 send_message() 并行，不破坏旧代码。"""
    from src import bootstrap
    from src.domain.operations.send_text import send_text

    bootstrap.enable_dpi_awareness()
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    input_sys = bootstrap.create_input(config)

    result = send_text(vision, input_sys, window, config, logger, contact, message)
    logger.close()
    return result.success
