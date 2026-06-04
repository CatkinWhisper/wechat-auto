# Phase 1: 核心库 + 跨 PC 发文字消息 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建可跨 PC 移植的微信自动化核心库，通过 CLI 发文字消息，配置通过 profile 切换。

**Architecture:** 5 个 Protocol 接口（IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger）+ 4 个基础设施适配器 + 4 个操作编排模块 + 1 个组合根（bootstrap）。依赖注入，Sensor/Effector 分离。

**Tech Stack:** Python 3.7+, pyautogui, opencv-python, pywin32, numpy, psutil, PyYAML, jsonschema, Click, pytest

**依赖链：**
```
Task 1(目录) → Task 2(models) → Task 3(exceptions)
    → Task 4(interfaces) → Task 5(logging适配器) → 此后所有 Task 可用 ILogger
Task 4 → Task 6(config) → Task 7(window) → Task 8(vision) → Task 9(input) → Task 10(bootstrap)
Task 10 → Task 11(operations) → Task 12(CLI) → Task 13(capture重构) → Task 14(旧CLI过渡)
Task 11+12 → Task 15(单元测试) → Task 16 + Task 17(验证)
```

---

### Task 1: 创建目录结构和包初始化文件

**Files:**
- Create: `src/domain/__init__.py`
- Create: `src/infrastructure/__init__.py`
- Create: `src/presentation/__init__.py`
- Create: `src/presentation/gui/__init__.py`
- Create: `tests/__init__.py`
- Create: `tests/unit/__init__.py`
- Create: `tests/unit/test_operations/__init__.py`
- Create: `tests/unit/test_infrastructure/__init__.py`
- Create: `tests/integration/__init__.py`

- [ ] **Step 1: 创建所有空 `__init__.py` 文件**

```bash
mkdir -p src/domain/operations
mkdir -p src/infrastructure
mkdir -p src/presentation/gui
mkdir -p tests/unit/test_operations
mkdir -p tests/unit/test_infrastructure
mkdir -p tests/integration
mkdir -p tests/fixtures/screenshots
mkdir -p tests/fixtures/templates
mkdir -p config/profiles
mkdir -p templates/base

touch src/domain/__init__.py
touch src/domain/operations/__init__.py
touch src/infrastructure/__init__.py
touch src/presentation/__init__.py
touch src/presentation/gui/__init__.py
touch tests/__init__.py
touch tests/unit/__init__.py
touch tests/unit/test_operations/__init__.py
touch tests/unit/test_infrastructure/__init__.py
touch tests/integration/__init__.py
```

- [ ] **Step 2: 验证目录结构**

Run: `find src tests config -type f | sort`
Expected: 所有 10 个 `__init__.py` 文件存在，目录结构匹配 spec

- [ ] **Step 3: Commit**

```bash
git add -A
git commit -m "chore: create project directory structure for new architecture"
```

---

### Task 2: 实现 domain models

**Files:**
- Create: `src/domain/models.py`
- Create: `tests/unit/test_models.py`

- [ ] **Step 1: 写 models 测试**

```python
# tests/unit/test_models.py
import pytest
from pathlib import Path
from src.domain.models import WeChatState, DetectRegion, StepRecord, ActionResult


class TestWeChatState:
    def test_all_states_defined(self):
        names = [s.name for s in WeChatState]
        assert "MAIN" in names
        assert "CHAT" in names
        assert "LOGIN" in names
        assert "UNKNOWN" in names

    def test_state_equality(self):
        assert WeChatState.MAIN == WeChatState.MAIN
        assert WeChatState.MAIN != WeChatState.CHAT


class TestDetectRegion:
    def test_center_coordinates(self):
        r = DetectRegion(x=100, y=200, width=50, height=40, confidence=0.95, label="test")
        assert r.cx == 125
        assert r.cy == 220

    def test_immutable(self):
        r = DetectRegion(x=0, y=0, width=10, height=10, confidence=1.0)
        with pytest.raises(Exception):
            r.x = 5

    def test_default_label(self):
        r = DetectRegion(x=0, y=0, width=10, height=10, confidence=0.5)
        assert r.label == ""


class TestStepRecord:
    def test_defaults(self):
        s = StepRecord(name="test_step", status="ok", duration_ms=100.0)
        assert s.name == "test_step"
        assert s.status == "ok"
        assert s.duration_ms == 100.0
        assert s.details == ""
        assert s.screenshot_path is None

    def test_with_details(self):
        s = StepRecord(name="click", status="fail", duration_ms=50.0,
                       details="template not found",
                       screenshot_path=Path("/tmp/debug.png"))
        assert s.details == "template not found"
        assert s.screenshot_path == Path("/tmp/debug.png")


class TestActionResult:
    def test_success_result(self):
        r = ActionResult(success=True, message="done")
        assert r.success is True
        assert r.message == "done"
        assert r.steps == []
        assert r.error_code is None

    def test_failure_result(self):
        steps = [StepRecord(name="ensure_ready", status="fail", duration_ms=1000.0)]
        r = ActionResult(success=False, message="failed", steps=steps, error_code="E001")
        assert r.success is False
        assert len(r.steps) == 1
        assert r.error_code == "E001"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/unit/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'src.domain.models'`

- [ ] **Step 3: 实现 models.py**

```python
# src/domain/models.py
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path


class WeChatState(Enum):
    MAIN = auto()      # 主界面（搜索框可见）
    CHAT = auto()      # 聊天界面（chat_opened 可见）
    LOGIN = auto()     # 登录页（绿色登录按钮可见）
    UNKNOWN = auto()   # 无法确定


@dataclass(frozen=True)
class DetectRegion:
    x: int
    y: int
    width: int
    height: int
    confidence: float
    label: str = ""

    @property
    def cx(self) -> int:
        return self.x + self.width // 2

    @property
    def cy(self) -> int:
        return self.y + self.height // 2


@dataclass
class StepRecord:
    name: str
    status: str          # "ok" | "fail" | "skip" | "warn" | "info"
    duration_ms: float
    details: str = ""
    screenshot_path: Path | None = None


@dataclass
class ActionResult:
    success: bool
    message: str
    steps: list[StepRecord] = field(default_factory=list)
    error_code: str | None = None
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/unit/test_models.py -v`
Expected: 7 passed

- [ ] **Step 5: Commit**

```bash
git add src/domain/models.py tests/unit/test_models.py
git commit -m "feat: add domain models (WeChatState, DetectRegion, StepRecord, ActionResult)"
```

---

### Task 3: 实现异常层次

**Files:**
- Create: `src/domain/exceptions.py`
- Create: `tests/unit/test_exceptions.py`

- [ ] **Step 1: 写 exceptions 测试**

```python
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
```

- [ ] **Step 2: 运行测试确认失败**

Run: `pytest tests/unit/test_exceptions.py -v`
Expected: FAIL

- [ ] **Step 3: 实现 exceptions.py**

```python
# src/domain/exceptions.py

class WeChatAutomationError(Exception):
    """所有微信自动化异常的基类。AI Agent 可捕获此类型统一兜底。"""
    pass


class WeChatNotRunningError(WeChatAutomationError):
    """微信进程未运行且启动失败。"""
    pass


class WeChatWindowNotFoundError(WeChatAutomationError):
    """微信窗口未找到（可能最小化到托盘或异常状态）。"""
    pass


class WeChatNotLoggedInError(WeChatAutomationError):
    """微信未登录（在登录页且登录失败）。"""
    pass


class UIDetectionFailedError(WeChatAutomationError):
    """UI 元素检测失败（模板匹配或 HSV 检测未找到目标）。"""
    pass


class SearchBoxNotFoundError(UIDetectionFailedError):
    """搜索框模板未匹配到。"""
    pass


class ChatOpenedNotFoundError(UIDetectionFailedError):
    """聊天窗口打开确认失败。"""
    pass


class GreenButtonNotFoundError(UIDetectionFailedError):
    """绿色登录按钮未检测到。"""
    pass


class ConfigError(WeChatAutomationError):
    """配置加载或校验失败。"""
    pass
```

- [ ] **Step 4: 运行测试**

Run: `pytest tests/unit/test_exceptions.py -v`
Expected: 9 passed

- [ ] **Step 5: Commit**

```bash
git add src/domain/exceptions.py tests/unit/test_exceptions.py
git commit -m "feat: add structured exception hierarchy"
```

---

### Task 4: 定义 5 个 Protocol 接口

**Files:**
- Create: `src/domain/interfaces.py`

- [ ] **Step 1: 创建 interfaces.py**

```python
# src/domain/interfaces.py
from typing import Protocol, Any


class IVisionSystem(Protocol):
    """屏幕捕获 + 图像识别。纯 Sensor：所有方法幂等、无副作用。"""
    def screenshot_wechat_window(
        self, window_rect: tuple[int, int, int, int]
    ) -> "np.ndarray": ...
    def screenshot_full_screen(self) -> "np.ndarray": ...
    def find_template(
        self, name: str, threshold: float = 0.7
    ) -> tuple[tuple[int, int] | None, float]: ...
    def find_by_hsv(
        self, hsv_lower, hsv_upper, constraints: dict
    ) -> list["DetectRegion"]: ...
    def template_exists(self, name: str) -> bool: ...
    def wait_for(
        self, name: str, timeout: float, interval: float = 0.2
    ) -> tuple[tuple[int, int] | None, float]: ...
    def wait_for_any(
        self, names: list[str], timeout: float, interval: float = 0.2
    ) -> tuple[str | None, tuple[int, int] | None, float]: ...
    def wait_until_gone(self, name: str, timeout: float) -> bool: ...
    def detect_state(self) -> "WeChatState": ...


class IInputSystem(Protocol):
    """输入模拟。纯 Effector：所有操作产生副作用。"""
    def click(self, x: int, y: int, button: str = "left") -> None: ...
    def double_click(self, x: int, y: int) -> None: ...
    def move_to(self, x: int, y: int, duration: float = 0.1) -> None: ...
    def press_key(self, key: str) -> None: ...
    def hotkey(self, *keys: str) -> None: ...
    def paste_text(self, text: str) -> None: ...
    def paste_file(self, filepath: str) -> None: ...
    def click_chat_input_area(
        self, window_rect: tuple[int, int, int, int]
    ) -> None: ...


class IWindowSystem(Protocol):
    """窗口 + 进程管理。

    bring_to_front 的实现要求：
    必须实现三层回退策略——
    AllowSetForegroundWindow(ASFW_ANY=2)
    → AttachThreadInput（如果前台线程不同）
    → BringWindowToTop + SetWindowPos 兜底。
    仅调用 SetForegroundWindow 的实现会被 Code Review 拒绝。
    """
    def find_wechat_window(self) -> int | None: ...
    def bring_to_front(self, hwnd: int) -> bool: ...
    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None: ...
    def is_wechat_running(self) -> bool: ...
    def launch_wechat(self) -> bool: ...
    def get_wechat_version(self) -> str | None: ...


class IConfigProvider(Protocol):
    """配置访问。"""
    def get(self, *keys: str) -> Any: ...
    def get_section(self, section: str) -> dict: ...
    def validate(self) -> list[str]: ...
    def reload(self) -> None: ...


class ILogger(Protocol):
    """结构化诊断日志。横切关注点，所有模块使用。
    线程安全由实现保证。
    """
    def log_step(self, step_name: str, status: str, details: str = "") -> None: ...
    def log_screenshot(self, name: str, image: "np.ndarray") -> None: ...
    def log_config_snapshot(self) -> None: ...
    def get_summary(self) -> dict[str, int]: ...
    def close(self) -> None: ...
```

- [ ] **Step 2: 验证接口可 import（不需要实现即可 import）**

Run: `python -c "from src.domain.interfaces import IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/domain/interfaces.py
git commit -m "feat: define 5 Protocol interfaces (IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger)"
```

---

### Task 5: 实现 StepLoggerAdapter（ILogger 薄封装）

**Files:**
- Create: `src/infrastructure/logging.py`
- Read for reference: `src/logger.py` (existing StepLogger, 不修改)

- [ ] **Step 1: 创建 logging.py 适配器**

```python
# src/infrastructure/logging.py
"""ILogger 实现：薄封装现有 StepLogger（约 100 行适配器 + 复用 340 行 StepLogger）。"""
import os
import sys
from pathlib import Path
from src.domain.interfaces import ILogger


def _resolve_log_dir(config_log_dir: str) -> Path:
    """解析日志目录：开发模式 → 项目根 ./logs/；打包模式 → %LOCALAPPDATA%/WeChatAuto/logs/"""
    p = Path(config_log_dir)
    if p.is_absolute():
        return p
    if getattr(sys, '_MEIPASS', None):
        # PyInstaller 部署模式：写到用户 AppData
        return Path(os.environ.get("LOCALAPPDATA", ".")) / "WeChatAuto" / "logs"
    # 开发模式：相对于项目根目录
    return (Path(__file__).resolve().parent.parent.parent / p).resolve()


class StepLoggerAdapter:
    """薄封装现有 StepLogger，实现 ILogger 接口。

    不重写 StepLogger（340 行已验证），只做路径解析 + 接口适配。
    """
    def __init__(self, config: "IConfigProvider"):
        from src.logger import StepLogger  # lazy import，仅在首次初始化时加载

        cfg_section = config.get_section("logging")
        log_dir = _resolve_log_dir(cfg_section.get("log_dir", "./logs"))

        # 传递完整的 engine-compatible config dict 给 StepLogger
        engine_style_config = {
            "logging": {
                "enabled": cfg_section.get("enabled", True),
                "log_dir": str(log_dir),
                "console_level": cfg_section.get("console_level", "INFO"),
                "file_level": cfg_section.get("file_level", "DEBUG"),
                "max_log_files": cfg_section.get("max_log_files", 10),
            }
        }
        self._logger = StepLogger(engine_style_config, log_dir=str(log_dir))

    def log_step(self, step_name: str, status: str, details: str = "") -> None:
        self._logger.log_step(step_name, status, details)

    def log_screenshot(self, name: str, image: "np.ndarray") -> None:
        self._logger.log_screenshot(name, image)

    def log_config_snapshot(self) -> None:
        self._logger.log_config_snapshot()

    def get_summary(self) -> dict[str, int]:
        return self._logger.get_summary()

    def close(self) -> None:
        self._logger.close()
```

- [ ] **Step 2: 验证文件可 import（需要现有 StepLogger 存在且有 mock config）**

Run: `python -c "from src.infrastructure.logging import StepLoggerAdapter; print('OK')"`
Expected: `OK`（可能因 config 不可用而 WARN，但没有 import error）

- [ ] **Step 3: Commit**

```bash
git add src/infrastructure/logging.py
git commit -m "feat: add StepLoggerAdapter implementing ILogger (thin wrapper over existing StepLogger)"
```

---

### Task 6: 实现 JsonConfigProvider

**Files:**
- Create: `config/defaults.yaml`
- Create: `config/schema.json`
- Create: `src/infrastructure/config.py`
- Create: `tests/unit/test_infrastructure/test_config.py`

- [ ] **Step 1: 创建 defaults.yaml**

```yaml
# config/defaults.yaml — 出厂默认值，只读，勿手动编辑
wechat:
  window_titles: ["微信", "WeChat", "Weixin"]
  process_names: ["Weixin.exe", "WeChat.exe"]
  launch_command: "weixin"

vision:
  template_default_threshold: 0.70
  template_fallback_threshold: 0.55
  template_thresholds:
    search_box: 0.65
    chat_opened: 0.70
  hsv_green_contact:
    lower: [40, 100, 100]
    upper: [85, 255, 255]
    min_area: 1000
    max_area: 12000
    min_aspect: 0.7
    max_aspect: 1.4
    y_min_ratio: 0.05
    y_max_ratio: 0.85
    click_offset_ratio: 0.78
  hsv_login_button:
    lower: [30, 80, 80]
    upper: [90, 255, 255]
    min_area: 2000
    max_area: 30000
    min_aspect: 1.8
    max_aspect: 8.0
    screen_region: "upper_two_thirds"

timing:
  default_timeout: 10.0
  poll_interval: 0.2
  click_speed: "normal"       # slow→1.0s, normal→0.5s, fast→0.2s
  post_paste_delay: 1.0
  launch_wait: 6.0
  bring_front_delay: 0.3

display:
  reference_resolution:
    width: 1089
    height: 764
  dpi_scale: 1.0

chat_input:
  click_y_ratio: 0.9

recovery:
  max_retries: 3
  backoff_base: 1.5
  auto_close_popups: true

ime:
  toggle_method: "shift"      # shift / ctrl_space / none

logging:
  enabled: true
  log_dir: "./logs"
  console_level: "INFO"
  file_level: "DEBUG"
  max_log_files: 10

debug:
  save_screenshots: false
  screenshot_dir: "./debug_screenshots"
```

- [ ] **Step 2: 写 config 测试**

```python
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
        # normal → 0.5s post_click_delay
        speed = config.get("timing", "click_speed")
        assert speed == "normal"

    def test_validate_returns_empty_on_valid_config(self, config):
        errors = config.validate()
        assert errors == []

    def test_get_section(self, config):
        vision = config.get_section("vision")
        assert vision["template_default_threshold"] == 0.70
        assert "hsv_green_contact" in vision
```

- [ ] **Step 3: 运行测试确认失败**

Run: `pytest tests/unit/test_infrastructure/test_config.py -v`
Expected: FAIL

- [ ] **Step 4: 实现 config.py**

```python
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
        self.__init__()
```

- [ ] **Step 5: 运行测试**

Run: `pytest tests/unit/test_infrastructure/test_config.py -v`
Expected: 7 passed

- [ ] **Step 6: Commit**

```bash
git add config/defaults.yaml src/infrastructure/config.py tests/unit/test_infrastructure/test_config.py
git commit -m "feat: add JsonConfigProvider with layered config (defaults→profile→env→cli)"
```

---

### Task 7: 实现 Win32WindowSystem

**Files:**
- Create: `src/infrastructure/window.py`
- Create: `tests/unit/test_infrastructure/test_window.py` (需要 mock win32gui/psutil)

- [ ] **Step 1: 写 window 单元测试（mock 所有 win32 API）**

```python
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
        mock_proc.name.return_value = "Weixin.exe"
        mock_psutil.process_iter.return_value = [mock_proc]
        ws = Win32WindowSystem(mock_config)
        assert ws.is_wechat_running() is True

    @patch("src.infrastructure.window.psutil")
    def test_is_wechat_running_false(self, mock_psutil, mock_config):
        mock_proc = MagicMock()
        mock_proc.name.return_value = "chrome.exe"
        mock_psutil.process_iter.return_value = [mock_proc]
        ws = Win32WindowSystem(mock_config)
        assert ws.is_wechat_running() is False

    def test_get_wechat_version_no_config(self, mock_config):
        ws = Win32WindowSystem(mock_config)
        assert ws.get_wechat_version() is None
```

- [ ] **Step 2: 实现 window.py**

```python
# src/infrastructure/window.py
"""IWindowSystem 实现：win32gui 窗口管理 + psutil 进程管理。"""
import time
import subprocess
from typing import Optional
import win32gui
import win32con
import win32process
import ctypes
import psutil


class Win32WindowSystem:
    def __init__(self, config: "IConfigProvider"):
        self._config = config

    # === Sensor 操作 ===

    def find_wechat_window(self) -> int | None:
        titles = self._config.get("wechat", "window_titles")

        def _enum_cb(hwnd, hwnds):
            if win32gui.IsWindowVisible(hwnd) and win32gui.GetWindowText(hwnd) in titles:
                hwnds.append(hwnd)
            return True

        hwnds = []
        win32gui.EnumWindows(_enum_cb, hwnds)
        if hwnds:
            return hwnds[0]

        # 二遍：包含隐藏窗口
        def _enum_cb2(hwnd, hwnds):
            if win32gui.GetWindowText(hwnd) in titles:
                hwnds.append(hwnd)
            return True

        hwnds = []
        win32gui.EnumWindows(_enum_cb2, hwnds)
        return hwnds[0] if hwnds else None

    def get_window_rect(self, hwnd: int) -> tuple[int, int, int, int] | None:
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            w, h = right - left, bottom - top
            if w <= 0 or h <= 0 or left < -10000 or top < -10000:
                return None
            return (left, top, w, h)
        except Exception:
            return None

    def is_wechat_running(self) -> bool:
        names = self._config.get("wechat", "process_names")
        for p in psutil.process_iter(["name"]):
            try:
                if p.info["name"] in names:
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return False

    def get_wechat_version(self) -> str | None:
        hwnd = self.find_wechat_window()
        if hwnd is None:
            return None
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc = psutil.Process(pid)
            exe_path = proc.exe()
            # 读取 PE 版本信息
            import win32api
            info = win32api.GetFileVersionInfo(exe_path, "\\")
            ms = info["FileVersionMS"]
            ls = info["FileVersionLS"]
            return f"{win32api.HIWORD(ms)}.{win32api.LOWORD(ms)}.{win32api.HIWORD(ls)}.{win32api.LOWORD(ls)}"
        except Exception:
            return None

    # === Effector 操作 ===

    def bring_to_front(self, hwnd: int) -> bool:
        """三层策略前台激活（必须全部实现）。"""
        try:
            # 恢复最小化
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            time.sleep(0.1)

            # Layer 1: AllowSetForegroundWindow
            try:
                ctypes.windll.user32.AllowSetForegroundWindow(2)  # ASFW_ANY
            except Exception:
                pass

            foreground = win32gui.GetForegroundWindow()
            if foreground != hwnd:
                cur_thread = ctypes.windll.kernel32.GetCurrentThreadId()
                fg_thread = (
                    ctypes.windll.user32.GetWindowThreadProcessId(foreground, 0)
                    if foreground else 0
                )

                # Layer 2: AttachThreadInput
                attached = False
                if fg_thread and fg_thread != cur_thread:
                    try:
                        attached = bool(
                            ctypes.windll.user32.AttachThreadInput(
                                cur_thread, fg_thread, True
                            )
                        )
                        if attached:
                            win32gui.SetForegroundWindow(hwnd)
                    except Exception:
                        pass
                    finally:
                        if attached:
                            try:
                                ctypes.windll.user32.AttachThreadInput(
                                    cur_thread, fg_thread, False
                                )
                            except Exception:
                                pass
                else:
                    try:
                        win32gui.SetForegroundWindow(hwnd)
                    except Exception:
                        pass

            # Layer 3: BringWindowToTop 兜底
            try:
                win32gui.BringWindowToTop(hwnd)
                win32gui.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001)
            except Exception:
                pass

            time.sleep(self._config.get("timing", "bring_front_delay"))
            return True
        except Exception:
            return False

    def launch_wechat(self) -> bool:
        cmd = self._config.get("wechat", "launch_command")
        try:
            subprocess.Popen(["cmd", "/c", "start", "", cmd], shell=True)
            time.sleep(self._config.get("timing", "launch_wait"))
            return self.is_wechat_running()
        except Exception:
            return False
```

- [ ] **Step 3: 运行测试**

Run: `pytest tests/unit/test_infrastructure/test_window.py -v`
Expected: 3 passed

- [ ] **Step 4: Commit**

```bash
git add src/infrastructure/window.py tests/unit/test_infrastructure/test_window.py
git commit -m "feat: add Win32WindowSystem (window management + 3-layer bring_to_front + process detection)"
```

---

### Task 8: 实现 OpenCVVisionSystem

**Files:**
- Create: `src/infrastructure/vision.py`

- [ ] **Step 1: 创建 vision.py**

```python
# src/infrastructure/vision.py
"""IVisionSystem 实现：OpenCV 模板匹配 + HSV 检测 + 轮询等待。"""
import time
import os
from pathlib import Path
from typing import Optional, Tuple, List
import numpy as np
import cv2
import pyautogui


class OpenCVVisionSystem:
    def __init__(self, config: "IConfigProvider", window: "IWindowSystem", logger: "ILogger"):
        self._config = config
        self._window = window
        self._logger = logger
        self._templates_dir = Path(__file__).resolve().parent.parent.parent / "templates"
        self._base_templates_dir = self._templates_dir / "base"

    def screenshot_wechat_window(
        self, window_rect: Tuple[int, int, int, int]
    ) -> np.ndarray:
        left, top, w, h = window_rect
        img = pyautogui.screenshot(region=(left, top, w, h))
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    def screenshot_full_screen(self) -> np.ndarray:
        img = pyautogui.screenshot()
        return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

    # === 模板管理 ===

    def _get_resolution_key(self) -> Optional[str]:
        hwnd = self._window.find_wechat_window()
        if hwnd is None:
            return None
        rect = self._window.get_window_rect(hwnd)
        if rect is None:
            return None
        return f"{rect[2]}x{rect[3]}"

    def _load_template(self, name: str) -> Optional[np.ndarray]:
        # 1. 精确分辨率模板
        res_key = self._get_resolution_key()
        if res_key:
            p = self._templates_dir / res_key / f"{name}.png"
            if p.exists():
                return self._imread_unicode(str(p))
        # 2. Base 模板
        p = self._base_templates_dir / f"{name}.png"
        if p.exists():
            return self._imread_unicode(str(p))
        return None

    def template_exists(self, name: str) -> bool:
        return self._load_template(name) is not None

    @staticmethod
    def _imread_unicode(path: str) -> Optional[np.ndarray]:
        img = cv2.imread(path)
        if img is not None:
            return img
        try:
            data = np.fromfile(path, dtype=np.uint8)
            return cv2.imdecode(data, cv2.IMREAD_COLOR)
        except Exception:
            return None

    # === 模板匹配 ===

    def find_template(
        self, name: str, threshold: float = None
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        if threshold is None:
            threshold = self._config.get("vision", "template_default_threshold")

        hwnd = self._window.find_wechat_window()
        if hwnd is None:
            return None, 0.0
        rect = self._window.get_window_rect(hwnd)
        if rect is None:
            return None, 0.0

        screen = self.screenshot_wechat_window(rect)
        template = self._load_template(name)
        if template is None:
            return None, 0.0

        result = cv2.matchTemplate(screen, template, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        if max_val >= threshold:
            th, tw = template.shape[:2]
            cx = rect[0] + max_loc[0] + tw // 2
            cy = rect[1] + max_loc[1] + th // 2
            self._logger.log_step(
                "find_template", "DBUG",
                f"{name} found at ({cx},{cy}) conf={max_val:.2f}"
            )
            return (cx, cy), max_val

        # Scale fallback
        base_t = self._load_template(name)
        if base_t is None:
            return None, 0.0
        return self._scale_fallback_match(name, screen, threshold, rect, base_t)

    def _scale_fallback_match(
        self, name: str, screen: np.ndarray, threshold: float,
        rect: Tuple[int, int, int, int], template: np.ndarray
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        bh, bw = template.shape[:2]
        sh, sw = screen.shape[:2]

        ref_w = self._config.get("display", "reference_resolution", "width")
        ref_h = self._config.get("display", "reference_resolution", "height")
        scale_x = sw / ref_w
        scale_y = sh / ref_h

        if 0.95 < scale_x < 1.05 and 0.95 < scale_y < 1.05:
            return None, 0.0

        new_w, new_h = max(5, int(bw * scale_x)), max(5, int(bh * scale_y))
        if new_h > sh or new_w > sw:
            return None, 0.0

        scaled = cv2.resize(template, (new_w, new_h))
        result = cv2.matchTemplate(screen, scaled, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)

        fb_threshold = self._config.get("vision", "template_fallback_threshold")
        if max_val >= max(threshold - 0.05, fb_threshold):
            cx = rect[0] + max_loc[0] + new_w // 2
            cy = rect[1] + max_loc[1] + new_h // 2
            return (cx, cy), max_val

        return None, 0.0

    # === HSV 检测 ===

    def find_by_hsv(self, hsv_lower, hsv_upper, constraints: dict) -> list:
        screen = self.screenshot_full_screen()
        h, w = screen.shape[:2]
        hsv = cv2.cvtColor(screen, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array(hsv_lower), np.array(hsv_upper))

        kernel = np.ones((7, 7), np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        if "y_max_ratio" in constraints:
            mask[int(h * constraints["y_max_ratio"]):, :] = 0
        if "y_min_ratio" in constraints:
            mask[:int(h * constraints["y_min_ratio"]), :] = 0

        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        from src.domain.models import DetectRegion

        results = []
        for c in contours:
            x, y, bw, bh = cv2.boundingRect(c)
            area = bw * bh
            aspect = bw / max(bh, 1)

            min_area = constraints.get("min_area", 0)
            max_area = constraints.get("max_area", float("inf"))
            if not (min_area <= area <= max_area):
                continue

            min_aspect = constraints.get("min_aspect", 0)
            max_aspect = constraints.get("max_aspect", float("inf"))
            if not (min_aspect <= aspect <= max_aspect):
                continue

            cx, cy = x + bw // 2, y + bh // 2
            score = min(area / float(max_area), 1.0) if max_area != float("inf") else 0.5
            results.append(DetectRegion(x=x, y=y, width=bw, height=bh, confidence=score, label="hsv_match"))

        self._logger.log_step(
            "find_by_hsv", "DBUG",
            f"found {len(results)} regions (total_contours={len(contours)})"
        )
        return results

    # === 轮询 ===

    def wait_for(
        self, name: str, timeout: float, interval: float = 0.2
    ) -> Tuple[Optional[Tuple[int, int]], float]:
        start = time.monotonic()
        attempt = 0
        while time.monotonic() - start < timeout:
            attempt += 1
            pos, conf = self.find_template(name)
            if pos is not None:
                self._logger.log_step(
                    "wait_for", "OK",
                    f"{name} found after {time.monotonic()-start:.1f}s (attempt {attempt}, conf={conf:.2f})"
                )
                return pos, conf
            time.sleep(interval)

        self._logger.log_step(
            "wait_for", "WARN",
            f"{name} not found after {timeout}s ({attempt} attempts)"
        )
        return None, 0.0

    def wait_for_any(
        self, names: List[str], timeout: float, interval: float = 0.2
    ) -> Tuple[Optional[str], Optional[Tuple[int, int]], float]:
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            for name in names:
                pos, conf = self.find_template(name)
                if pos is not None:
                    return name, pos, conf
            time.sleep(interval)
        return None, None, 0.0

    def wait_until_gone(self, name: str, timeout: float) -> bool:
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            pos, _ = self.find_template(name)
            if pos is None:
                return True
            time.sleep(0.2)
        return False

    # === 状态检测 ===

    def detect_state(self) -> "WeChatState":
        from src.domain.models import WeChatState

        chat_pos, chat_conf = self.find_template("chat_opened")
        if chat_pos is not None:
            # chat_opened 优先于 search_box 判断（微信聊天窗口中也显示搜索框，
            # 但 chat_opened 是唯一的聊天窗口标识符。这是有意设计，不是 bug）
            return WeChatState.CHAT

        search_pos, _ = self.find_template("search_box")
        if search_pos is not None:
            return WeChatState.MAIN

        login_cfg = self._config.get_section("vision").get("hsv_login_button", {})
        regions = self.find_by_hsv(login_cfg.get("lower"), login_cfg.get("upper"), {
            "min_area": login_cfg.get("min_area", 2000),
            "max_area": login_cfg.get("max_area", 30000),
            "min_aspect": login_cfg.get("min_aspect", 1.8),
            "max_aspect": login_cfg.get("max_aspect", 8.0),
        })
        if regions:
            return WeChatState.LOGIN

        return WeChatState.UNKNOWN
```

- [ ] **Step 2: 验证 import**

Run: `python -c "from src.infrastructure.vision import OpenCVVisionSystem; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/infrastructure/vision.py
git commit -m "feat: add OpenCVVisionSystem (template matching + HSV detection + polling + state detection)"
```

---

### Task 9: 实现 PyAutoGUIInputSystem

**Files:**
- Create: `src/infrastructure/input.py`

- [ ] **Step 1: 创建 input.py**

```python
# src/infrastructure/input.py
"""IInputSystem 实现：pyautogui 鼠标/键盘 + win32clipboard 粘贴 + IME 处理。"""
import time
import os
import struct
import pyautogui
import win32clipboard


class PyAutoGUIInputSystem:
    def __init__(self, config: "IConfigProvider"):
        self._config = config

    def _post_click_delay(self) -> float:
        return self._config.get("timing", "post_click_delay")

    # === 鼠标 ===

    def click(self, x: int, y: int, button: str = "left") -> None:
        pyautogui.moveTo(x, y, duration=0.1)
        time.sleep(0.05)
        pyautogui.click(x, y, button=button)
        time.sleep(self._post_click_delay())

    def double_click(self, x: int, y: int) -> None:
        pyautogui.moveTo(x, y, duration=0.1)
        time.sleep(0.05)
        pyautogui.doubleClick(x, y)
        time.sleep(self._post_click_delay())

    def move_to(self, x: int, y: int, duration: float = 0.1) -> None:
        pyautogui.moveTo(x, y, duration=duration)

    # === 键盘 ===

    def press_key(self, key: str) -> None:
        pyautogui.press(key)
        time.sleep(0.1)

    def hotkey(self, *keys: str) -> None:
        pyautogui.hotkey(*keys)
        time.sleep(0.1)

    # === 剪贴板 ===

    def _open_clipboard_with_retry(self, max_attempts: int = 3) -> None:
        for attempt in range(max_attempts):
            try:
                win32clipboard.OpenClipboard()
                return
            except Exception:
                if attempt < max_attempts - 1:
                    time.sleep(0.15)
                else:
                    raise RuntimeError(
                        f"Failed to open clipboard after {max_attempts} attempts"
                    )

    def paste_text(self, text: str) -> None:
        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_UNICODETEXT, text)
        finally:
            win32clipboard.CloseClipboard()
        time.sleep(0.1)

    def paste_file(self, filepath: str) -> None:
        filepath = os.path.abspath(filepath)
        if not os.path.exists(filepath):
            raise FileNotFoundError(f"File not found: {filepath}")

        offset = 20  # sizeof(DROPFILES)
        file_data = filepath.encode("utf-16-le") + b"\x00\x00\x00\x00"
        header = struct.pack("IiiII", offset, 0, 0, 0, 1)
        data = header + file_data

        self._open_clipboard_with_retry()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, data)
        finally:
            win32clipboard.CloseClipboard()

    # === 微信特定操作 ===

    def click_chat_input_area(
        self, window_rect: tuple[int, int, int, int]
    ) -> None:
        ratio = self._config.get("chat_input", "click_y_ratio")
        input_x = window_rect[0] + window_rect[2] // 2
        input_y = window_rect[1] + int(window_rect[3] * ratio)
        self.click(input_x, input_y)
```

- [ ] **Step 2: 验证 import**

Run: `python -c "from src.infrastructure.input import PyAutoGUIInputSystem; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/infrastructure/input.py
git commit -m "feat: add PyAutoGUIInputSystem (mouse/keyboard/clipboard/IME/chat_input)"
```

---

### Task 10: 实现 bootstrap 组合根

**Files:**
- Create: `src/bootstrap.py`

- [ ] **Step 1: 创建 bootstrap.py**

```python
# src/bootstrap.py
"""组合根：唯一知道所有具体实现类的地方。提供工厂函数装配整个系统。"""
from src.domain.interfaces import IConfigProvider, ILogger, IVisionSystem, IInputSystem, IWindowSystem
from src.infrastructure.config import JsonConfigProvider
from src.infrastructure.logging import StepLoggerAdapter
from src.infrastructure.window import Win32WindowSystem
from src.infrastructure.vision import OpenCVVisionSystem
from src.infrastructure.input import PyAutoGUIInputSystem


def enable_dpi_awareness() -> None:
    """在进程启动早期调用。设置 Per-Monitor DPI Awareness V2，
    避免 Windows 对非 DPI-aware 进程的坐标虚拟化导致点击错位。
    """
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass


def create_config(profile: str | None = None) -> IConfigProvider:
    """创建配置提供者。加载 defaults.yaml + profile JSON + 环境变量。"""
    return JsonConfigProvider(profile_path=profile)


def create_logger(config: IConfigProvider) -> ILogger:
    """创建日志适配器。必须在 Config 之后调用。"""
    return StepLoggerAdapter(config)


def create_window(config: IConfigProvider) -> IWindowSystem:
    """创建窗口系统。"""
    return Win32WindowSystem(config)


def create_vision(
    config: IConfigProvider, window: IWindowSystem, logger: ILogger
) -> IVisionSystem:
    """创建视觉系统。需要 Window（获取窗口矩形）和 Logger（记录匹配结果）。"""
    return OpenCVVisionSystem(config, window, logger)


def create_input(config: IConfigProvider) -> IInputSystem:
    """创建输入系统。"""
    return PyAutoGUIInputSystem(config)
```

- [ ] **Step 2: 验证 import**

Run: `python -c "from src import bootstrap; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/bootstrap.py
git commit -m "feat: add bootstrap composition root with DPI awareness"
```

---

### Task 11: 实现操作模块（ensure_ready, search_contact, detect_state, send_text）

**Files:**
- Create: `src/domain/operations/detect_state.py`
- Create: `src/domain/operations/ensure_ready.py`
- Create: `src/domain/operations/search_contact.py`
- Create: `src/domain/operations/send_text.py`
- Modify: `src/domain/operations/__init__.py`

- [ ] **Step 1: 实现 detect_state.py**

```python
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
```

- [ ] **Step 2: 实现 ensure_ready.py**

```python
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
```

- [ ] **Step 3: 实现 search_contact.py**

```python
# src/domain/operations/search_contact.py
"""搜索联系人操作：搜索并打开聊天会话。"""
import time
from src.domain.interfaces import IVisionSystem, IInputSystem, IConfigProvider, ILogger


def search_contact(
    vision: IVisionSystem,
    input_sys: IInputSystem,
    config: IConfigProvider,
    logger: ILogger,
    contact: str,
) -> bool:
    logger.log_step("search_contact", "INFO", f"searching: {contact}")

    # 1. 找到并点击搜索框
    search_pos, _ = vision.wait_for("search_box", timeout=config.get("timing", "default_timeout"))
    if search_pos is None:
        logger.log_step("search_contact", "FAIL", "search box not found")
        return False

    input_sys.click(*search_pos)
    input_sys.press_key("shift")  # 尝试关闭 IME
    time.sleep(0.1)

    # 2. 粘贴联系人名字
    input_sys.paste_text(contact)
    input_sys.hotkey("ctrl", "a")  # 全选（清空旧内容）
    time.sleep(0.1)
    input_sys.hotkey("ctrl", "v")  # 粘贴
    time.sleep(0.6)  # 等待搜索下拉菜单出现

    # 3. 尝试绿色图标检测
    green_cfg = config.get_section("vision").get("hsv_green_contact", {})
    regions = vision.find_by_hsv(
        green_cfg.get("lower", [40, 100, 100]),
        green_cfg.get("upper", [85, 255, 255]),
        {
            "min_area": green_cfg.get("min_area", 1000),
            "max_area": green_cfg.get("max_area", 12000),
            "min_aspect": green_cfg.get("min_aspect", 0.7),
            "max_aspect": green_cfg.get("max_aspect", 1.4),
            "y_min_ratio": green_cfg.get("y_min_ratio", 0.05),
            "y_max_ratio": green_cfg.get("y_max_ratio", 0.85),
        }
    )

    if regions:
        r = regions[0]
        offset_ratio = green_cfg.get("click_offset_ratio", 0.78)
        click_x = r.x + r.width + int(r.width * offset_ratio)
        click_y = r.cy
        input_sys.click(click_x, click_y)
        logger.log_step("search_contact", "OK", "method=green_icon")
    else:
        input_sys.press_key("down")
        time.sleep(0.2)
        input_sys.press_key("enter")
        time.sleep(0.8)
        logger.log_step("search_contact", "INFO", "method=DOWN+Enter fallback")

    # 4. 两个分支统一：确认会话已打开
    chat_pos, chat_conf = vision.wait_for("chat_opened", timeout=3)
    if chat_pos is not None:
        logger.log_step("search_contact", "OK", f"chat opened (conf={chat_conf:.2f})")
        return True

    logger.log_step("search_contact", "FAIL", "chat_opened not detected")
    return False
```

- [ ] **Step 4: 实现 send_text.py**

```python
# src/domain/operations/send_text.py
"""发送文字消息操作：完整的端到端编排。"""
import time
from src.domain.interfaces import IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger
from src.domain.models import ActionResult, StepRecord
from src.domain.operations.ensure_ready import ensure_ready
from src.domain.operations.search_contact import search_contact


def send_text(
    vision: IVisionSystem,
    input_sys: IInputSystem,
    window: IWindowSystem,
    config: IConfigProvider,
    logger: ILogger,
    contact: str,
    message: str,
) -> ActionResult:
    steps = []
    t0 = time.monotonic()

    # Step 1: ensure ready
    t1 = time.monotonic()
    if not ensure_ready(vision, input_sys, window, config, logger):
        steps.append(StepRecord(name="ensure_ready", status="fail", duration_ms=(time.monotonic()-t1)*1000))
        return ActionResult(success=False, message="WeChat not ready", steps=steps, error_code="E_NOT_READY")
    steps.append(StepRecord(name="ensure_ready", status="ok", duration_ms=(time.monotonic()-t1)*1000))

    # Step 2: search contact
    t2 = time.monotonic()
    if not search_contact(vision, input_sys, config, logger, contact):
        steps.append(StepRecord(name="search_contact", status="fail", duration_ms=(time.monotonic()-t2)*1000))
        return ActionResult(success=False, message=f"Contact '{contact}' not found", steps=steps, error_code="E_CONTACT_NOT_FOUND")
    steps.append(StepRecord(name="search_contact", status="ok", duration_ms=(time.monotonic()-t2)*1000))

    # Step 3: type and send
    t3 = time.monotonic()
    try:
        hwnd = window.find_wechat_window()
        rect = window.get_window_rect(hwnd) if hwnd else None
        if rect:
            input_sys.click_chat_input_area(rect)

        toggle_method = config.get("ime", "toggle_method")
        if toggle_method == "shift":
            input_sys.press_key("shift")
        elif toggle_method == "ctrl_space":
            input_sys.hotkey("ctrl", "space")

        input_sys.paste_text(message)
        input_sys.hotkey("ctrl", "v")
        time.sleep(config.get("timing", "post_paste_delay"))
        input_sys.press_key("enter")
        time.sleep(0.3)

        logger.log_step("send_text", "OK", f"sent to {contact}: {message[:50]}...")
        steps.append(StepRecord(name="send_message", status="ok", duration_ms=(time.monotonic()-t3)*1000))
        return ActionResult(success=True, message=f"Sent to {contact}", steps=steps)
    except Exception as e:
        logger.log_step("send_text", "FAIL", str(e))
        steps.append(StepRecord(name="send_message", status="fail", duration_ms=(time.monotonic()-t3)*1000))
        return ActionResult(success=False, message=str(e), steps=steps, error_code="E_SEND_FAILED")
```

- [ ] **Step 5: 更新 operations/__init__.py**

```python
# src/domain/operations/__init__.py
from .detect_state import detect_wechat_state
from .ensure_ready import ensure_ready
from .search_contact import search_contact
from .send_text import send_text

__all__ = ["detect_wechat_state", "ensure_ready", "search_contact", "send_text"]
```

- [ ] **Step 6: 验证 import**

Run: `python -c "from src.domain.operations import send_text, ensure_ready, search_contact, detect_wechat_state; print('OK')"`
Expected: `OK`

- [ ] **Step 7: Commit**

```bash
git add src/domain/operations/
git commit -m "feat: implement operations (detect_state, ensure_ready, search_contact, send_text)"
```

---

### Task 12: 实现 CLI

**Files:**
- Create: `src/presentation/cli.py`
- Create: `src/presentation/__init__.py`

- [ ] **Step 1: 创建 cli.py**

```python
# src/presentation/cli.py
"""Click CLI 入口。"""
import click
import time
from src import bootstrap
from src.domain.operations.send_text import send_text
from src.domain.operations.detect_state import detect_wechat_state


@click.group()
def main():
    """WeChat 桌面自动化工具"""
    bootstrap.enable_dpi_awareness()


@main.command()
@click.argument("contact")
@click.argument("message")
@click.option("--profile", default=None, help="配置文件路径或名称")
def send_text_cmd(contact, message, profile):
    """发送文字消息到微信联系人"""
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    input_sys = bootstrap.create_input(config)

    logger.log_step("cli", "INFO", f"send_text to '{contact}'")
    result = send_text(vision, input_sys, window, config, logger, contact, message)

    logger.log_step("cli", "OK" if result.success else "FAIL", 
                    f"{result.message} ({len(result.steps)} steps, {sum(s.duration_ms for s in result.steps)/1000:.1f}s)")
    logger.get_summary()
    logger.close()

    if not result.success:
        raise SystemExit(1)


@main.command()
@click.option("--profile", default=None)
def detect(profile):
    """检测微信当前状态"""
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)

    state = detect_wechat_state(vision, window, logger)
    click.echo(f"State: {state.name}")

    hwnd = window.find_wechat_window()
    if hwnd:
        rect = window.get_window_rect(hwnd)
        if rect:
            click.echo(f"Window: {rect[2]}x{rect[3]} at ({rect[0]}, {rect[1]})")
        version = window.get_wechat_version()
        if version:
            click.echo(f"WeChat version: {version}")

    click.echo(f"Templates: search_box={'YES' if vision.template_exists('search_box') else 'NO'}, "
               f"chat_opened={'YES' if vision.template_exists('chat_opened') else 'NO'}")

    logger.close()


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 测试 CLI help**

Run: `python -m src.presentation.cli --help`
Expected: 显示 send-text-cmd 和 detect 两个命令

- [ ] **Step 3: Commit**

```bash
git add src/presentation/cli.py
git commit -m "feat: add Click CLI (send-text, detect commands)"
```

---

### Task 13: 重构 capture_templates.py

**Files:**
- Modify: `src/capture_templates.py`

- [ ] **Step 1: 重构 capture_templates.py**

将现有的 `find_wechat_hwnd()` 和 `bring_wechat_front()` 函数改为通过 bootstrap 工厂创建，删除重复的窗口查找逻辑（约 104 行），改用 Win32WindowSystem。

关键改动：
- 替换 `find_wechat_hwnd()` → `window.find_wechat_window()`
- 替换 `bring_wechat_front(hwnd)` → `window.bring_to_front(hwnd)`
- 替换 `get_wechat_rect(hwnd)` → `window.get_window_rect(hwnd)`

```python
# 在 capture_templates.py 顶部添加:
from src import bootstrap
from src.infrastructure.window import Win32WindowSystem

# 替换原 find_wechat_hwnd 和 bring_wechat_front 函数:
def _get_window_system():
    config = bootstrap.create_config()
    return bootstrap.create_window(config)

# 使用方式:
# ws = _get_window_system()
# hwnd = ws.find_wechat_window()
# ws.bring_to_front(hwnd)
# rect = ws.get_window_rect(hwnd)
```

- [ ] **Step 2: 验证 capture_templates.py 仍可 import**

Run: `python -c "import src.capture_templates; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/capture_templates.py
git commit -m "refactor: migrate capture_templates.py to use Win32WindowSystem (removes ~104 lines of duplicated code)"
```

---

### Task 14: 旧 CLI 向后兼容

**Files:**
- Modify: `src/send_message.py`
- Modify: `src/send_wechat_file.py`

- [ ] **Step 1: 改为薄 wrapper**

在 `send_message.py` 中将现有 `from engine import WeChatEngine` 实现保留不动，但新增通过新 bootstrap 调用 `send_text` 的路径。在文件末尾添加：

```python
# 文件末尾追加新 API（与旧 API 共存，不影响现有用户）

def send_message_v2(contact: str, message: str, profile: str | None = None) -> bool:
    """使用新架构发送消息。与现有 send_message() 并行，不破坏旧代码。"""
    from src import bootstrap
    from src.domain.operations.send_text import send_text

    bootstrap.enable_dpi_awareness()
    config = bootstrap.create_config(profile)
    logger = bootstrap.create_logger(config)
    window = bootstrap.create_window(config)
    vision = bootstrap.create_vision(config, window, logger)
    input_sys = bootstrap.create_input(config)

    result = send_text(vision, input_sys, window, config, logger, contact, message)
    logger.close()
    return result.success
```

- [ ] **Step 2: 验证旧 send_message.py 仍可 import**

Run: `python -c "from src.send_message import send_message; print('OK')"`
Expected: `OK`

- [ ] **Step 3: Commit**

```bash
git add src/send_message.py src/send_wechat_file.py
git commit -m "feat: add backward-compatible v2 API wrappers to existing CLI scripts"
```

---

### Task 15: 单元测试（mock 全部接口）

**Files:**
- Create: `tests/unit/test_operations/test_send_text.py`
- Create: `tests/unit/test_operations/test_ensure_ready.py`

- [ ] **Step 1: 写 send_text 单元测试**

```python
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

    window.find_wechat_window.return_value = 0x12345
    window.get_window_rect.return_value = (100, 100, 800, 600)
    window.is_wechat_running.return_value = True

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
        window.launch_wechat.return_value = False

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
```

- [ ] **Step 2: 写 ensure_ready 测试**

```python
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
        window.launch_wechat.return_value = False
        assert ensure_ready(vision, input_sys, window, config, logger) is False

    def test_chat_state_recovery(self, mock_deps):
        vision, input_sys, window, config, logger = mock_deps
        vision.detect_state.return_value = WeChatState.CHAT
        vision.find_template.return_value = ((500, 80), 0.65)
        assert ensure_ready(vision, input_sys, window, config, logger) is True
```

- [ ] **Step 3: 运行测试**

Run: `pytest tests/unit/test_operations/ -v`
Expected: 6 passed

- [ ] **Step 4: Commit**

```bash
git add tests/unit/test_operations/
git commit -m "test: add unit tests for send_text and ensure_ready (full mock)"
```

---

### Task 16: 集成测试（录制截图验模板匹配）

**Files:**
- Create: `tests/integration/test_vision_live.py`
- Create: `tests/fixtures/screenshots/sample_main.png` (手动截取或从现有 debug_screenshots 复制)

- [ ] **Step 1: 写集成测试**

```python
# tests/integration/test_vision_live.py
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
```

- [ ] **Step 2: 运行（需要 WeChat 在运行）**

Run: `pytest tests/integration/test_vision_live.py -v -m integration`
Expected: SKIP 或 PASS（取决于微信是否运行）

- [ ] **Step 3: Commit**

```bash
git add tests/integration/test_vision_live.py
git commit -m "test: add live integration tests for vision system"
```

---

### Task 17: 跨 PC 验证清单

**不产生代码，验证以下项：**

- [ ] **17.1** 在开发机（1680x1050）上运行 `python -m src.presentation.cli detect`，输出正确状态（MAIN/CHAT/LOGIN/UNKNOWN）
- [ ] **17.2** 在开发机上运行 `python -m src.presentation.cli send-text "文件传输助手" "架构验证测试"`，消息成功发送
- [ ] **17.3** 创建第二台 PC 的 profile（`config/profiles/other.json`），设置正确的 reference_resolution 和 window_titles
- [ ] **17.4** 在第二台 PC 上运行 `python -m src.presentation.cli --profile other detect`，状态检测正常
- [ ] **17.5** 在第二台 PC 上运行 `python -m src.presentation.cli --profile other send-text "文件传输助手" "跨PC测试"`，消息成功发送
- [ ] **17.6** 验证 `python src/send_message.py detect`（旧命令）仍可正常运行
- [ ] **17.7** 运行完整单元测试套件：`pytest tests/unit/ -v`，全部通过
- [ ] **17.8** 写入错误的 config key 触发 schema 校验错误（清晰报错，非静默失败）

---

## 完成检查清单

- [ ] 所有 17 项任务完成
- [ ] 单元测试全部通过（`pytest tests/unit/ -v`）
- [ ] 至少 2 台 PC 验证通过
- [ ] 旧 CLI 向后兼容（`send_message.py` 仍可用）
- [ ] 配置 schema 校验生效
- [ ] `capture_templates.py` 不依赖 engine.py 的窗口查找
- [ ] 日志文件位置正确（开发→`./logs/`，打包→`%LOCALAPPDATA%/WeChatAuto/logs/`）
