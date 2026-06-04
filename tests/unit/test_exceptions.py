# tests/unit/test_exceptions.py
import pytest
from src.domain.exceptions import (
    WeChatAutomationError,
    WeChatNotRunningError,
    WeChatWindowNotFoundError,
    WeChatNotLoggedInError,
    UIDetectionFailedError,
    SearchBoxNotFoundError,
    ChatOpenedNotFoundError,
    GreenButtonNotFoundError,
    ConfigError,
)


class TestExceptionHierarchy:
    def test_base_exception(self):
        with pytest.raises(WeChatAutomationError):
            raise WeChatAutomationError("base error")

    def test_not_running_is_base(self):
        with pytest.raises(WeChatAutomationError):
            raise WeChatNotRunningError("not running")

    def test_window_not_found_is_base(self):
        with pytest.raises(WeChatAutomationError):
            raise WeChatWindowNotFoundError("window not found")

    def test_not_logged_in_is_base(self):
        with pytest.raises(WeChatAutomationError):
            raise WeChatNotLoggedInError("not logged in")

    def test_ui_detection_is_base(self):
        with pytest.raises(WeChatAutomationError):
            raise UIDetectionFailedError("ui detection failed")

    def test_search_box_is_ui_detection(self):
        with pytest.raises(UIDetectionFailedError):
            raise SearchBoxNotFoundError("search box not found")

    def test_chat_opened_is_ui_detection(self):
        with pytest.raises(UIDetectionFailedError):
            raise ChatOpenedNotFoundError("chat not opened")

    def test_green_button_is_ui_detection(self):
        with pytest.raises(UIDetectionFailedError):
            raise GreenButtonNotFoundError("green button not found")

    def test_config_error_is_base(self):
        with pytest.raises(WeChatAutomationError):
            raise ConfigError("bad config")
