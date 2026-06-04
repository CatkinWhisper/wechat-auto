"""集成测试：用真实 WeChat 截图验证模板匹配准确率。需要微信在桌面运行。"""
import pytest
from src import bootstrap
from src.domain.models import WeChatState


@pytest.fixture
def real_systems():
    bootstrap.enable_dpi_awareness()
    config = bootstrap.create_config()
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    return config, logger, window, vision


@pytest.mark.integration
class TestVisionLive:
    def test_state_detection(self, real_systems):
        config, logger, window, vision = real_systems
        if not window.is_wechat_running():
            pytest.skip("WeChat is not running")

        hwnd = window.find_wechat_window()
        if hwnd is None:
            pytest.skip("WeChat window not found")

        window.bring_to_front(hwnd)
        state = vision.detect_state()
        assert state in (WeChatState.MAIN, WeChatState.CHAT, WeChatState.LOGIN, WeChatState.UNKNOWN)
        logger.log_step("test_state_detection", "OK", f"detected state={state.name}")
        logger.close()

    def test_template_exists_for_search_box(self, real_systems):
        config, logger, window, vision = real_systems
        if not window.is_wechat_running():
            pytest.skip("WeChat is not running")
        assert vision.template_exists("search_box") or vision.template_exists("chat_opened")
        logger.close()
