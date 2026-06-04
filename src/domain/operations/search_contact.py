# src/domain/operations/search_contact.py
"""搜索联系人操作：搜索并打开聊天会话。"""
import time
from src.domain.interfaces import IVisionSystem, IInputSystem, IConfigProvider, ILogger


def search_contact(
    vision: IVisionSystem,
    input_sys: IInputSystem,
    config: IConfigProvider,
    logger: ILogger,
    contact: str,
) -> bool:
    logger.log_step("search_contact", "INFO", f"searching: {contact}")

    # 1. 找到并点击搜索框
    search_pos, _ = vision.wait_for("search_box", timeout=config.get("timing", "default_timeout"))
    if search_pos is None:
        logger.log_step("search_contact", "FAIL", "search box not found")
        return False

    input_sys.click(*search_pos)

    # 2. 粘贴联系人名字
    input_sys.paste_text(contact)
    input_sys.hotkey("ctrl", "a")  # 全选（清空旧内容）
    time.sleep(0.1)
    input_sys.hotkey("ctrl", "v")  # 粘贴
    time.sleep(0.6)  # 等待搜索下拉菜单出现

    # 3. 尝试绿色图标检测
    green_cfg = config.get_section("vision").get("hsv_green_contact", {})
    regions = vision.find_green_contact_icon()

    if regions:
        r = regions[0]
        offset_ratio = green_cfg.get("click_offset_ratio", 0.78)
        click_x = r.x + r.width + int(r.width * offset_ratio)
        click_y = r.cy
        input_sys.click(click_x, click_y)
        logger.log_step("search_contact", "OK", "method=green_icon")
    else:
        input_sys.press_key("down")
        time.sleep(0.2)
        input_sys.press_key("enter")
        time.sleep(0.8)
        logger.log_step("search_contact", "INFO", "method=DOWN+Enter fallback")

    # 4. 两个分支统一：确认会话已打开
    chat_pos, chat_conf = vision.wait_for("chat_opened", timeout=3)
    if chat_pos is not None:
        logger.log_step("search_contact", "OK", f"chat opened (conf={chat_conf:.2f})")
        return True

    logger.log_step("search_contact", "FAIL", "chat_opened not detected")
    return False
