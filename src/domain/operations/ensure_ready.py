# src/domain/operations/ensure_ready.py
"""微信就绪检查操作：确保微信在主界面，处理启动/登录/恢复。"""
import time
from src.domain.interfaces import IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger
from src.domain.models import WeChatState
from src.domain.operations.detect_state import detect_wechat_state


def ensure_ready(
    vision: IVisionSystem,
    input_sys: IInputSystem,
    window: IWindowSystem,
    config: IConfigProvider,
    logger: ILogger,
) -> bool:
    logger.log_step("ensure_ready", "INFO", "checking WeChat readiness...")

    # 1. 确保微信在运行
    if not window.is_wechat_running():
        logger.log_step("ensure_ready", "INFO", "WeChat not running, launching...")
        launched, launch_error = window.launch_wechat()
        if not launched:
            logger.log_step("ensure_ready", "FAIL", f"failed to launch WeChat: {launch_error}")
            return False
        logger.log_step("ensure_ready", "OK", "WeChat launched")

    # 2. 查找窗口。隐藏窗口先尝试显示，无效才重新启动
    hwnd = window.find_wechat_window()
    if hwnd is not None and not window.is_window_visible(hwnd):
        logger.log_step("ensure_ready", "WARN", "window exists but hidden, trying to show...")
        window.bring_to_front(hwnd)  # 现在 bring_to_front 会处理隐藏窗口（SW_SHOW）
        time.sleep(0.5)
        if not window.is_window_visible(hwnd):
            logger.log_step("ensure_ready", "WARN", "show failed, re-launching...")
            hwnd = None  # 触发下面的重试

    if hwnd is None:
        launched, launch_error = window.launch_wechat()
        if not launched:
            logger.log_step("ensure_ready", "FAIL", f"window not found and re-launch failed: {launch_error}")
            return False
        hwnd = window.find_wechat_window()
        if hwnd is None:
            logger.log_step("ensure_ready", "FAIL", "WeChat window still not found after re-launch")
            return False

    # 3. 聚焦窗口（三层策略：恢复最小化 → 前台激活 → BringWindowToTop）
    if not window.bring_to_front(hwnd):
        logger.log_step("ensure_ready", "FAIL", "cannot activate WeChat window")
        return False
    time.sleep(0.3)

    # 验证窗口确实在前台（bring_to_front 可能静默失败）
    if not window.is_foreground():
        logger.log_step("ensure_ready", "WARN", "window not in foreground, retrying bring_to_front...")
        # 二次尝试
        window.bring_to_front(hwnd)
        time.sleep(0.5)
        if not window.is_foreground():
            logger.log_step("ensure_ready", "FAIL", "WeChat window cannot be brought to foreground")
            return False

    # 3. 状态检测与恢复（最多 3 次循环）
    for attempt in range(config.get("recovery", "max_retries")):
        state = detect_wechat_state(vision, window, logger)
        logger.log_step("ensure_ready", "INFO", f"attempt {attempt+1}: state={state.name}")

        if state == WeChatState.MAIN:
            logger.log_step("ensure_ready", "OK", "main interface ready")
            return True

        if state == WeChatState.CHAT:
            # 从聊天界面返回主界面：点击窗口左上角返回按钮
            # 注意：不能用 Esc！Esc 在某些微信版本会关闭窗口
            hwnd = window.find_wechat_window()
            if hwnd:
                rect = window.get_window_rect(hwnd)
                if rect:
                    # 返回按钮在窗口左上角约 (65, 30) 像素位置
                    back_x = rect[0] + 65
                    back_y = rect[1] + 30
                    input_sys.click(back_x, back_y)
                    time.sleep(0.5)
                    logger.log_step("ensure_ready", "INFO", "clicked back button to return from chat")
                    continue
            # 如果找不到窗口，回退到按 Esc（尽管可能关窗口）
            input_sys.press_key("esc")
            time.sleep(0.5)
            logger.log_step("ensure_ready", "WARN", "Esc fallback (window rect unavailable)")
            continue

        if state == WeChatState.LOGIN:
            regions = vision.find_login_button()
            if not regions:
                logger.log_step("ensure_ready", "WARN", f"Login button not detected on attempt {attempt+1}")
                time.sleep(1.0)
                continue
            logger.log_step("ensure_ready", "INFO", "clicking login button...")
            input_sys.click(regions[0].cx, regions[0].cy)
            pos, _ = vision.wait_for("search_box", timeout=config.get("timing", "default_timeout"))
            if pos is not None:
                logger.log_step("ensure_ready", "OK", "login successful")
                return True
            logger.log_step("ensure_ready", "WARN", f"Login attempt {attempt+1} failed, retrying...")
            time.sleep(2.0)
            continue

        if state == WeChatState.UNKNOWN:
            input_sys.press_key("esc")  # 尝试关闭可能的弹窗
            time.sleep(0.5)

    logger.log_step("ensure_ready", "FAIL", f"could not reach main interface after {config.get('recovery', 'max_retries')} attempts")
    return False
