"""组合根：唯一知道所有具体实现类的地方。提供工厂函数装配整个系统。"""
from src.domain.interfaces import IConfigProvider, ILogger, IVisionSystem, IInputSystem, IWindowSystem
from src.infrastructure.config import JsonConfigProvider
from src.infrastructure.logging import StepLoggerAdapter
from src.infrastructure.window import Win32WindowSystem
from src.infrastructure.vision import OpenCVVisionSystem
from src.infrastructure.input import PyAutoGUIInputSystem
from dataclasses import dataclass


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


@dataclass
class AppDeps:
    """所有已装配的系统依赖。"""
    config: IConfigProvider
    logger: ILogger
    window: IWindowSystem
    vision: IVisionSystem
    input: IInputSystem


def make_deps(profile: str | None = None) -> AppDeps:
    """一站式装配：创建并连接所有依赖。"""
    config = create_config(profile)
    logger = create_logger(config)
    window = create_window(config)
    vision = create_vision(config, window, logger)
    input_sys = create_input(config)
    return AppDeps(config=config, logger=logger, window=window, vision=vision, input=input_sys)
