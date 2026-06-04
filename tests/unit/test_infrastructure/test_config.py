# tests/unit/test_infrastructure/test_config.py
import pytest
import json
from pathlib import Path
from src.infrastructure.config import JsonConfigProvider


@pytest.fixture
def config():
    return JsonConfigProvider()


class TestJsonConfigProvider:
    def test_loads_defaults(self, config):
        assert config.get("wechat", "process_names") == ["Weixin.exe", "WeChat.exe"]

    def test_deep_merge_profile(self, tmp_path, config):
        profile = tmp_path / "test.json"
        profile.write_text(json.dumps({
            "display": {"reference_resolution": {"width": 1920, "height": 1080}},
            "wechat": {"window_titles": ["WeChat"]}
        }), encoding="utf-8")
        config.load_profile(str(profile))
        assert config.get("display", "reference_resolution", "width") == 1920
        assert config.get("display", "reference_resolution", "height") == 1080
        # 未被覆盖的保持 defaults
        assert config.get("wechat", "process_names") == ["Weixin.exe", "WeChat.exe"]
        # 被覆盖的
        assert config.get("wechat", "window_titles") == ["WeChat"]

    def test_key_error_on_missing_path(self, config):
        with pytest.raises(KeyError):
            config.get("nonexistent", "key")

    def test_click_speed_translation(self, config):
        speed = config.get("timing", "click_speed")
        assert speed == "normal"

    def test_validate_returns_empty_on_valid_config(self, config):
        errors = config.validate()
        assert errors == []

    def test_get_section(self, config):
        vision = config.get_section("vision")
        assert vision["template_default_threshold"] == 0.70
        assert "hsv_green_contact" in vision
