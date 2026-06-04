# src/domain/operations/__init__.py
from .detect_state import detect_wechat_state
from .ensure_ready import ensure_ready
from .search_contact import search_contact
from .send_text import send_text

__all__ = ["detect_wechat_state", "ensure_ready", "search_contact", "send_text"]
