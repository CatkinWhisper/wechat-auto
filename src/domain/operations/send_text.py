# src/domain/operations/send_text.py
"""发送文字消息操作：完整的端到端编排。"""
import time
from src.domain.interfaces import IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger
from src.domain.models import ActionResult, StepRecord
from src.domain.operations.ensure_ready import ensure_ready
from src.domain.operations.search_contact import search_contact


def send_text(
    vision: IVisionSystem,
    input_sys: IInputSystem,
    window: IWindowSystem,
    config: IConfigProvider,
    logger: ILogger,
    contact: str,
    message: str,
) -> ActionResult:
    steps = []
    t0 = time.monotonic()

    # Step 1: ensure ready
    t1 = time.monotonic()
    if not ensure_ready(vision, input_sys, window, config, logger):
        steps.append(StepRecord(name="ensure_ready", status="fail", duration_ms=(time.monotonic()-t1)*1000))
        return ActionResult(success=False, message="WeChat not ready", steps=steps, error_code="E_NOT_READY")
    steps.append(StepRecord(name="ensure_ready", status="ok", duration_ms=(time.monotonic()-t1)*1000))

    # Step 2: search contact
    t2 = time.monotonic()
    if not search_contact(vision, input_sys, config, logger, contact):
        steps.append(StepRecord(name="search_contact", status="fail", duration_ms=(time.monotonic()-t2)*1000))
        return ActionResult(success=False, message=f"Contact '{contact}' not found", steps=steps, error_code="E_CONTACT_NOT_FOUND")
    steps.append(StepRecord(name="search_contact", status="ok", duration_ms=(time.monotonic()-t2)*1000))

    # Step 3: type and send
    t3 = time.monotonic()
    try:
        hwnd = window.find_wechat_window()
        rect = window.get_window_rect(hwnd) if hwnd else None
        if rect is None:
            logger.log_step("send_text", "FAIL", "WeChat window lost")
            steps.append(StepRecord(name="send_message", status="fail", duration_ms=(time.monotonic()-t3)*1000))
            return ActionResult(success=False, message="WeChat window not found", steps=steps, error_code="E_WINDOW_LOST")
        input_sys.click_chat_input_area(rect)

        # 最终确认微信在前台（防止中间窗口被切换）
        if not window.is_foreground():
            hwnd = window.find_wechat_window()
            if hwnd:
                window.bring_to_front(hwnd)
                time.sleep(0.3)
            if not window.is_foreground():
                logger.log_step("send_text", "FAIL", "WeChat window lost focus before sending")
                steps.append(StepRecord(name="send_message", status="fail", duration_ms=(time.monotonic()-t3)*1000))
                return ActionResult(success=False, message="WeChat window lost focus", steps=steps, error_code="E_WINDOW_LOST")

        toggle_method = config.get("ime", "toggle_method")
        if toggle_method == "shift":
            input_sys.press_key("shift")
        elif toggle_method == "ctrl_space":
            input_sys.hotkey("ctrl", "space")

        input_sys.paste_text(message)
        input_sys.hotkey("ctrl", "v")
        time.sleep(config.get("timing", "post_paste_delay"))
        input_sys.press_key("enter")
        time.sleep(0.3)

        logger.log_step("send_text", "OK", f"sent to {contact}: {message[:50]}...")
        steps.append(StepRecord(name="send_message", status="ok", duration_ms=(time.monotonic()-t3)*1000))
        return ActionResult(success=True, message=f"Sent to {contact}", steps=steps)
    except Exception as e:
        logger.log_step("send_text", "FAIL", str(e))
        steps.append(StepRecord(name="send_message", status="fail", duration_ms=(time.monotonic()-t3)*1000))
        return ActionResult(success=False, message=str(e), steps=steps, error_code="E_SEND_FAILED")
