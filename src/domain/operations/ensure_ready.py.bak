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
        if not window.launch_wechat():
            logger.log_step("ensure_ready", "FAIL", "failed to launch WeChat")
            return False
        logger.log_step("ensure_ready", "OK", "WeChat launched")

    # 2. 查找并聚焦窗口
    hwnd = window.find_wechat_window()
    if hwnd is None:
        logger.log_step("ensure_ready", "FAIL", "WeChat window not found")
        return False
    window.bring_to_front(hwnd)
    time.sleep(0.3)

    # 3. 状态检测与恢复（最多 3 次循环）
    for attempt in range(config.get("recovery", "max_retries")):
        state = detect_wechat_state(vision, window, logger)
        logger.log_step("ensure_ready", "INFO", f"attempt {attempt+1}: state={state.name}")

        if state == WeChatState.MAIN:
            logger.log_step("ensure_ready", "OK", "main interface ready")
            return True

        if state == WeChatState.CHAT:
            # 点击搜索框返回主界面（宽松阈值，因为聊天模式下搜索框外观不同）
            search_pos, conf = vision.find_template("search_box", threshold=0.55)
            if search_pos is not None:
                input_sys.click(*search_pos)
                time.sleep(0.5)
                logger.log_step("ensure_ready", "INFO", "clicked search box to return from chat")
                continue
            logger.log_step("ensure_ready", "WARN", "CHAT state but search box not found")
            return True  # 搜索框在聊天窗口中也可用

        if state == WeChatState.LOGIN:
            login_cfg = config.get_section("vision").get("hsv_login_button", {})
            regions = vision.find_by_hsv(
                login_cfg.get("lower"), login_cfg.get("upper"), {
                    "min_area": login_cfg.get("min_area", 2000),
                    "max_area": login_cfg.get("max_area", 30000),
                    "min_aspect": login_cfg.get("min_aspect", 1.8),
                    "max_aspect": login_cfg.get("max_aspect", 8.0),
                }
            )
            if regions:
                logger.log_step("ensure_ready", "INFO", "clicking login button...")
                input_sys.click(regions[0].cx, regions[0].cy)
                pos, _ = vision.wait_for("search_box", timeout=config.get("timing", "default_timeout"))
                if pos is not None:
                    logger.log_step("ensure_ready", "OK", "login successful")
                    return True
                logger.log_step("ensure_ready", "FAIL", "login may have failed")
            return False

        if state == WeChatState.UNKNOWN:
            input_sys.press_key("esc")  # 尝试关闭可能的弹窗
            time.sleep(0.5)

    logger.log_step("ensure_ready", "FAIL", f"could not reach main interface after {config.get('recovery', 'max_retries')} attempts")
    return False
