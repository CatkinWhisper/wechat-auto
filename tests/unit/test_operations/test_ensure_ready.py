# tests/unit/test_operations/test_ensure_ready.py
import pytest
from unittest.mock import MagicMock
from src.domain.operations.ensure_ready import ensure_ready
from src.domain.models import WeChatState


@pytest.fixture
def mock_deps():
    vision = MagicMock()
    input_sys = MagicMock()
    window = MagicMock()
    config = MagicMock()
    logger = MagicMock()

    window.is_wechat_running.return_value = True
    window.find_wechat_window.return_value = 0x12345
    window.is_foreground.return_value = True
    vision.detect_state.return_value = WeChatState.MAIN

    config.get.side_effect = lambda *keys: {
        ("recovery", "max_retries"): 3,
        ("timing", "default_timeout"): 10.0,
    }.get(tuple(keys), None)
    config.get_section.return_value = {}

    return vision, input_sys, window, config, logger


class TestEnsureReady:
    def test_already_main(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        assert ensure_ready(vision, input_sys, window, config, logger) is True

    def test_not_running_cant_launch(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        window.is_wechat_running.return_value = False
        window.launch_wechat.return_value = (False, "test error")
        assert ensure_ready(vision, input_sys, window, config, logger) is False

    def test_chat_state_recovery(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        # First detect_state returns CHAT, after clicking search box it returns MAIN
        vision.detect_state.side_effect = [WeChatState.CHAT, WeChatState.MAIN]
        vision.find_template.return_value = ((500, 80), 0.65)
        assert ensure_ready(vision, input_sys, window, config, logger) is True
