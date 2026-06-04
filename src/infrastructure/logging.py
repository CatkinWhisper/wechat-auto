"""ILogger 实现：薄封装现有 StepLogger（约 100 行适配器 + 复用 340 行 StepLogger）。"""
import os
import sys
from pathlib import Path
from src.domain.interfaces import ILogger


def _resolve_log_dir(config_log_dir: str) -> Path:
    """解析日志目录：开发模式 -> 项目根 ./logs/；打包模式 -> %LOCALAPPDATA%/WeChatAuto/logs/"""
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
