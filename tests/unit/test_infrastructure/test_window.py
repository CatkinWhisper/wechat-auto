# tests/unit/test_infrastructure/test_window.py
import pytest
from unittest.mock import patch, MagicMock
from src.infrastructure.window import Win32WindowSystem


@pytest.fixture
def mock_config():
    cfg = MagicMock()
    cfg.get.side_effect = lambda *keys: {
        ("wechat", "window_titles"): ["微信", "WeChat"],
        ("wechat", "process_names"): ["Weixin.exe", "WeChat.exe"],
        ("wechat", "launch_command"): "weixin",
        ("timing", "launch_wait"): 6.0,
    }.get(keys, None)
    return cfg


class TestWin32WindowSystem:
    @patch("src.infrastructure.window.psutil")
    def test_is_wechat_running_true(self, mock_psutil, mock_config):
        mock_proc = MagicMock()
        mock_proc.info = {"name": "Weixin.exe"}
        mock_psutil.process_iter.return_value = [mock_proc]
        ws = Win32WindowSystem(mock_config)
        assert ws.is_wechat_running() is True

    @patch("src.infrastructure.window.psutil")
    def test_is_wechat_running_false(self, mock_psutil, mock_config):
        mock_proc = MagicMock()
        mock_proc.info = {"name": "chrome.exe"}
        mock_psutil.process_iter.return_value = [mock_proc]
        ws = Win32WindowSystem(mock_config)
        assert ws.is_wechat_running() is False

    @patch("src.infrastructure.window.win32gui.EnumWindows")
    def test_get_wechat_version_no_config(self, mock_enum, mock_config):
        mock_enum.return_value = None  # No windows enumerated
        ws = Win32WindowSystem(mock_config)
        assert ws.get_wechat_version() is None
