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
