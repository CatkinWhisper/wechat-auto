# tests/unit/test_operations/test_send_text.py
import pytest
from unittest.mock import MagicMock, patch
from src.domain.operations.send_text import send_text
from src.domain.models import WeChatState


@pytest.fixture
def mock_deps():
    vision = MagicMock()
    input_sys = MagicMock()
    window = MagicMock()
    config = MagicMock()
    logger = MagicMock()

    vision.detect_state.return_value = WeChatState.MAIN
    vision.wait_for.return_value = ((500, 300), 0.95)
    vision.find_template.return_value = ((500, 300), 0.95)
    vision.template_exists.return_value = True
    vision.find_by_hsv.return_value = []

    window.find_wechat_window.return_value = 0x12345
    window.get_window_rect.return_value = (100, 100, 800, 600)
    window.is_wechat_running.return_value = True
    window.is_foreground.return_value = True

    config.get.side_effect = lambda *keys: {
        ("recovery", "max_retries"): 3,
        ("timing", "default_timeout"): 10.0,
        ("timing", "post_paste_delay"): 1.0,
        ("chat_input", "click_y_ratio"): 0.9,
        ("ime", "toggle_method"): "shift",
    }.get(tuple(keys), None)
    config.get_section.return_value = {}

    return vision, input_sys, window, config, logger


class TestSendText:
    def test_success_path(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        result = send_text(vision, input_sys, window, config, logger, "张三", "你好")

        assert result.success is True
        assert "张三" in result.message
        assert len(result.steps) == 3  # ensure_ready, search_contact, send_message
        assert all(s.status == "ok" for s in result.steps)

    def test_ensure_ready_fails(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        window.is_wechat_running.return_value = False
        window.launch_wechat.return_value = (False, "test error")

        result = send_text(vision, input_sys, window, config, logger, "张三", "你好")

        assert result.success is False
        assert result.error_code == "E_NOT_READY"

    def test_contact_not_found(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        vision.wait_for.side_effect = [
            ((500, 300), 0.95),   # search_box found
            (None, 0.0),          # chat_opened NOT found
        ]

        result = send_text(vision, input_sys, window, config, logger, "不存在的联系人", "你好")

        assert result.success is False
        assert result.error_code == "E_CONTACT_NOT_FOUND"
