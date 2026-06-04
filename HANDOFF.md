# Handoff Document — v9.1 → v10.0 Architecture

> Target: Next Claude Code session picking up development.
> Written: 2026-06-03

---

## 1. What Happened This Session

Complete architecture redesign for cross-PC portability and extensibility.

**Before (v9.1):** Monolithic `engine.py` (~1150 lines God Class), dev-machine-only, CLI scripts glued on top.

**After (v10.0 design):** 5 Protocol interfaces + 4 infrastructure adapters + 4 operation modules + composition root. Profile system for cross-PC compatibility. Foundation designed to support sending files/video/voice/moments/payment/etc in future phases.

## 2. Key Documents

Read these in order:

| Order | File | What it is |
|-------|------|------------|
| 1 | `docs/superpowers/specs/2026-06-03-wechat-automation-platform-design.md` | **Approved spec** — 9 sections: goals, decisions, structure, data flow, config, roadmap, risks |
| 2 | `docs/superpowers/plans/2026-06-03-phase-1-core-library.md` | **Implementation plan** — 17 tasks with exact code, tests, file paths, commit messages |
| 3 | `docs/workflow_synthesis.txt` | Detailed architecture (3万字) — full interface definitions, module designs, data flow ASCII |

## 3. What To Do Next

**Execute Phase 1 implementation plan. Start at Task 1, proceed in dependency order.**

Quick start:
```
cd D:\Downloads\wechat-auto-scripts-dev
```

The plan is in `docs/superpowers/plans/2026-06-03-phase-1-core-library.md`. It uses checkbox (`- [ ]`) syntax for tracking. 17 tasks total.

**Execution mode:** Subagent-driven (recommended by user). Each task dispatches a fresh subagent. Review between tasks.

**Required skills to invoke:**
- `superpowers:subagent-driven-development` — main execution framework
- `superpowers:using-git-worktrees` — before any file modification, create isolated worktree

## 4. Architecture Summary (5 seconds)

```
src/
├── domain/
│   ├── interfaces.py    # IVisionSystem, IInputSystem, IWindowSystem, IConfigProvider, ILogger
│   ├── models.py        # ActionResult, WeChatState, DetectedRegion, StepRecord
│   ├── exceptions.py    # WeChatAutomationError hierarchy
│   └── operations/      # ensure_ready, search_contact, send_text, detect_state
├── infrastructure/
│   ├── vision.py        # OpenCV template matching + HSV + polling
│   ├── input.py         # PyAutoGUI clicks + keyboard + clipboard
│   ├── window.py        # Win32 window/process management (3-layer bring_to_front)
│   ├── config.py        # YAML defaults → profile JSON → env → CLI override
│   └── logging.py       # StepLoggerAdapter (thin wrap of existing StepLogger)
├── presentation/
│   └── cli.py           # Click CLI: send-text, detect
├── bootstrap.py         # Composition root + DPI awareness
└── tools/               # capture_templates (refactored), health_check

config/
├── defaults.yaml / schema.json / profiles/

tests/
├── unit/ (test_operations/, test_infrastructure/)
└── integration/
```

**Core principles:**
- All operations receive interfaces via dependency injection (no direct pyautogui/cv2 imports)
- Sensor = no side effects (IVisionSystem); Effector = has side effects (IInputSystem)
- Profile switching solves cross-PC: `--profile laptop-1920x1080`
- Existing code runs in parallel during migration, deprecated after extraction complete

## 5. Dependency Chain (Task Order)

```
Task 1  (dirs)
  → Task 2  (models)
    → Task 3  (exceptions)
      → Task 4  (interfaces)  →  Task 5  (logging)
        → Task 6  (config)
          → Task 7  (window)
            → Task 8  (vision)
              → Task 9  (input)
                → Task 10 (bootstrap)
                  → Task 11 (operations)
                    → Task 12 (CLI)
                      → Task 13 (capture refactor)
                        → Task 14 (old CLI compat)
                          → Task 15 (unit tests)
                            → Task 16 (integration tests)
                              → Task 17 (cross-PC verify)
```

## 6. Review History

This architecture passed **3 rounds of adversarial review** by Principal Software Architect (Opus 4.8):

| Round | Result | Issues Found |
|-------|--------|-------------|
| 1 | NEEDS WORK | 5 HIGH (logger missing, interface gaps, etc.) |
| 2 | NEEDS WORK | 3 FATAL + 2 HIGH (bootstrap循环依赖, 签名不完整, etc.) |
| 3 | **PASS** ✅ | 3 MEDIUM (文档润色, all fixed) |

## 7. WeChat Internals (from this session's analysis)

- Install: `D:\fox\Tencent\WeChat\File\Weixin\Weixin.exe` (v4.1.8.107)
- User data: `D:\fox\xwechat_files\wxid_50sv16pj56t422_2086\`
- Databases: All encrypted (contact.db, message_0.db, session.db)
- UI: Chromium Embedded Framework (CEF) — WeChat UI is HTML/CSS
- IPC: Mojo (mmmojo_64.dll)
- Plugins: RadiumWMPF (小程序), WeChatOcr, WeChatPlayer, XEditor
- Key insight: `all_users\login\key_info.db` is unencrypted SQLite with decryption keys
