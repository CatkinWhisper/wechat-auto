# src/domain/operations/detect_state.py
"""界面状态检测操作：薄包装 vision.detect_state() + 日志。"""
from src.domain.interfaces import IVisionSystem, IWindowSystem, ILogger
from src.domain.models import WeChatState


def detect_wechat_state(
    vision: IVisionSystem,
    window: IWindowSystem,
    logger: ILogger,
) -> WeChatState:
    hwnd = window.find_wechat_window()
    if hwnd is not None:
        window.bring_to_front(hwnd)

    state = vision.detect_state()
    logger.log_step("detect_state", "OK", f"state={state.name}")

    if state == WeChatState.UNKNOWN:
        # 二次确认
        pos, conf = vision.wait_for("search_box", timeout=2)
        if pos is not None:
            logger.log_step("detect_state", "INFO", "fallback found search_box")
            return WeChatState.MAIN

    return state
