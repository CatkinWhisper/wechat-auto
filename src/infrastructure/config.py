# src/infrastructure/config.py
"""IConfigProvider 实现：YAML defaults + JSON profile deep merge + jsonschema 校验。"""
import json
import os
import copy
import sys
from pathlib import Path
from typing import Any
import yaml


def _get_project_root() -> Path:
    """项目根目录：开发模式=向上两级；打包模式=sys._MEIPASS。"""
    if getattr(sys, '_MEIPASS', None):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent.parent


class JsonConfigProvider:
    """分层配置加载器。

    优先级（低→高）：defaults.yaml → profile JSON → 环境变量 WECHAT_* → CLI --override
    """

    # 翻译表：面向用户值 → 内部技术值
    CLICK_SPEED_MAP = {"slow": 1.0, "normal": 0.5, "fast": 0.2}

    def __init__(self, profile_path: str | None = None):
        root = _get_project_root()
        self._root = root
        self._profile_path = profile_path
        self._defaults_path = root / "config" / "defaults.yaml"
        self._schema_path = root / "config" / "schema.json"

        # 1. 加载 defaults
        with open(self._defaults_path, "r", encoding="utf-8") as f:
            self._data = yaml.safe_load(f)

        # 2. 加载 profile（如果指定）
        if profile_path:
            self.load_profile(profile_path)
        else:
            # 自动检测：环境变量 WECHAT_PROFILE
            env_profile = os.environ.get("WECHAT_PROFILE")
            if env_profile:
                p = Path(env_profile)
                if not p.is_absolute():
                    p = self._root / "config" / "profiles" / f"{env_profile}.json"
                if p.exists():
                    self.load_profile(str(p))

        # 3. 环境变量覆盖
        self._apply_env_overrides()

        # 4. 翻译表转换
        self._apply_translations()

    def load_profile(self, path: str) -> None:
        with open(path, "r", encoding="utf-8") as f:
            profile = json.load(f)
        self._deep_merge(self._data, profile)

    def _apply_env_overrides(self) -> None:
        for key, val in os.environ.items():
            if key.startswith("WECHAT_"):
                parts = key[7:].lower().split("__")
                node = self._data
                for part in parts[:-1]:
                    if part not in node:
                        node[part] = {}
                    node = node[part]
                node[parts[-1]] = val

    def _apply_translations(self) -> None:
        speed = self._data.get("timing", {}).get("click_speed", "normal")
        if 'post_click_delay' not in self._data.get('timing', {}):
            self._data.setdefault("timing", {})["post_click_delay"] = self.CLICK_SPEED_MAP.get(speed, 0.5)

    @staticmethod
    def _deep_merge(base: dict, override: dict) -> None:
        for k, v in override.items():
            if k in base and isinstance(base[k], dict) and isinstance(v, dict):
                JsonConfigProvider._deep_merge(base[k], v)
            else:
                base[k] = v

    def get(self, *keys: str) -> Any:
        node = self._data
        for k in keys:
            if not isinstance(node, dict):
                raise KeyError(
                    f"Config key '{k}' not found at path {'.'.join(keys)}. "
                    f"Current node type: {type(node).__name__}"
                )
            if k not in node:
                raise KeyError(
                    f"Config key '{k}' not found (full path: {'.'.join(keys)}). "
                    f"Available keys: {list(node.keys())}"
                )
            node = node[k]
        return node

    def get_section(self, section: str) -> dict:
        if section not in self._data:
            return {}
        val = self._data[section]
        if not isinstance(val, dict):
            return {}
        return copy.deepcopy(val)

    def validate(self) -> list[str]:
        if not self._schema_path.exists():
            return []  # schema 不存在时不阻塞（开发阶段）
        try:
            import jsonschema
            with open(self._schema_path, "r", encoding="utf-8") as f:
                schema = json.load(f)
            validator = jsonschema.Draft7Validator(schema)
            errors = [str(e.message) for e in validator.iter_errors(self._data)]
            return errors
        except Exception as e:
            return [f"Schema validation failed: {e}"]

    def reload(self) -> None:
        self.__init__(profile_path=self._profile_path)
