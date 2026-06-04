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
