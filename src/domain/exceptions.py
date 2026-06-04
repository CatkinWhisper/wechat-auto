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
