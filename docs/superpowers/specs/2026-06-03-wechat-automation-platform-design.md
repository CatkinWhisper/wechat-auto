# WeChat 桌面自动化平台 — 架构设计规格

> 版本: 1.0 | 日期: 2026-06-03 | 状态: 待审批
> 基于三派架构师竞争性设计 + 三轮独立审查通过

---

## 1. 项目目标

将现有 WeChat 自动化脚本（v9.1, 约1500行）重构为可扩展的跨 PC 平台。

**核心目标**：
- 在任何 Windows PC 上通过 profile 切换即可运行，无需修改代码
- 从"发文字消息"起步，未来可扩展到发文件/视频/语音/朋友圈/小程序等所有微信功能
- 不懂代码的用户通过 GUI 向导完成首次配置；AI Agent 通过 CLI/Python API 调用

---

## 2. 核心设计决策

### 决策 1：5 个接口，分层架构

| 接口 | 职责 | 类型 |
|------|------|------|
| `IVisionSystem` | 截图 + 模板匹配 + HSV + 轮询等待 | Sensor（纯观察） |
| `IInputSystem` | 鼠标点击 + 键盘 + 剪贴板 + 输入区域定位 | Effector（有副作用） |
| `IWindowSystem` | 窗口查找/聚焦/矩形 + 进程管理 | 混合（有意合并，见理由） |
| `IConfigProvider` | 分层配置 + Schema 校验 + 翻译表 | 基础设施 |
| `ILogger` | 结构化日志 + 失败截图 + 步骤追踪 | 横切关注点 |

### 决策 2：CLI 优先，GUI 后续

先建 Python 库核心，CLI 和 AI Agent 直接调用。GUI 配置向导是 Phase 2 的薄封装。

### 决策 3：Sensor/Effector 分离，不用 DSL

观察操作（Sensor）天然幂等可重试；执行操作（Effector）有边界副作用。编排用纯 Python 函数，不引入 YAML 执行引擎。

### 决策 4：Profile 系统 + Schema 校验

`defaults.yaml → profiles/{active}.json → 环境变量 → CLI --override` 四层合并。JSON Schema 校验防止配置错误。

### 决策 5：渐进迁移，新旧并行

从现有 engine.py 逐步提取，新旧代码并行运行，全部提取完成后标记 deprecated。

---

## 3. 目录结构

```
wechat-auto-scripts-dev/
├── src/
│   ├── domain/
│   │   ├── interfaces.py          # 5 个 Protocol 接口
│   │   ├── models.py              # ActionResult, WeChatState, DetectiveRegion
│   │   ├── exceptions.py          # 异常层次
│   │   └── operations/            # 每个微信操作一个文件
│   │       ├── ensure_ready.py / search_contact.py
│   │       ├── send_text.py / send_file.py
│   │       └── detect_state.py
│   ├── infrastructure/
│   │   ├── vision.py              # OpenCVVisionSystem
│   │   ├── input.py               # PyAutoGUIInputSystem
│   │   ├── window.py              # Win32WindowSystem
│   │   ├── config.py              # JsonConfigProvider
│   │   └── logging.py             # StepLoggerAdapter
│   ├── presentation/
│   │   ├── cli.py                 # Click CLI
│   │   └── gui/wizard.py          # Tkinter 配置向导 (Phase 2)
│   ├── bootstrap.py               # 组合根 + DPI awareness
│   └── tools/                     # capture_templates, health_check
├── config/
│   ├── schema.json / defaults.yaml / profiles/
├── templates/{resolution}/ + base/ + registry.json
├── tests/unit/ + integration/ + fixtures/
└── logs/
```

---

## 4. 核心数据流：发文字消息

```
CLI: send-text "张三" "你好会议改到3点"
  → bootstrap.create_config() → bootstrap.create_logger(config)
  → bootstrap.create_vision(config, logger) / input / window
  → send_text(vision, input, window, config, logger, contact, msg)
    → ensure_ready: 进程检测 → 窗口聚焦 → detect_state → 状态恢复
    → search_contact: wait_for("search_box") → 粘贴联系人 → HSV绿标/DOWN+Enter → wait_for("chat_opened")
    → 点击输入区(chat_input.click_y_ratio) → Shift关输入法 → 粘贴消息 → Enter发送
    → 返回 ActionResult(success, steps, error_code)
  → 打印结果 + 日志输出
```

---

## 5. 配置 Schema（核心节）

| Section | 关键字段 | 用途 |
|---------|---------|------|
| `wechat` | window_titles, process_names, launch_command | 微信版本适配 |
| `vision` | template_thresholds, hsv_green_contact, hsv_login_button | 图像识别参数 |
| `timing` | click_speed, poll_interval, post_paste_delay | 操作节奏 |
| `display` | reference_resolution, dpi_scale | 跨分辨率适配 |
| `chat_input` | click_y_ratio (default 0.9) | 输入框定位 |
| `recovery` | max_retries, auto_close_popups | 错误恢复 |
| `ime` | toggle_method (shift/ctrl_space/none) | 输入法处理 |

---

## 6. 实施路线图

### Phase 1：核心库 + 发文字消息（~2 周）

17 项任务，依赖链：`models → exceptions → interfaces → logging → config → window → vision → input → bootstrap → operations → CLI → capture重构 → 现有CLI过渡 → 单元测试 → 集成测试 → 跨PC验证`

**通过门槛**：2 台不同 PC 成功发文字消息 | 配置切换零代码 | Schema 校验生效 | capture_templates 不依赖 engine.py | 旧脚本向后兼容

### Phase 2：GUI 配置向导 + 发文件（~2 周）

Tkinter 向导：自动检测分辨率/DPI/微信版本 → 采集模板 → 测试 → 生成 profile → "测试发送"按钮

**通过门槛**：小白 5 分钟完成配置

### Phase 3：扩展生态（第 2 个月起）

发视频/语音/朋友圈/OCR 消息读取 | 插件发现机制 | 可选 REST API

---

## 7. 扩展模式

加新功能的标准流程（以"朋友圈发帖"为例）：
- **新增**：`operations/post_moments.py` (~100行) + 2个模板文件
- **修改**：`operations/__init__.py` (注册) + `cli.py` (+8行命令)
- **零改动**：5个接口、4个适配器、bootstrap、config
- 如需新底层能力（如OCR）：加接口 → 加适配器 → bootstrap 装配 → 操作使用

---

## 8. 风险清单（Top 8）

| 风险 | 严重度 | 核心缓解 |
|------|--------|----------|
| 微信 UI 更新改变布局 | CRITICAL | 版本检测 + 模板 registry + 健康检查 + 多策略回退 |
| 微信后台静默更新 | CRITICAL | 操作前检测 + 模板过期标记 |
| CEF 渲染像素级差异 | HIGH | 多分辨率模板 + scale fallback + 各 PC 独立采集 |
| IME 文字输入错误 | HIGH | 配置化 toggle + 优先粘贴 + 用户目视确认 |
| bring_to_front 实现不完整 | HIGH | 接口 docstring 强制三层策略 |
| 全屏应用阻止前台激活 | MEDIUM | DPI awareness + 日志警告 |
| 剪贴板锁定 | HIGH | 重试退避 + 断路器 + 逐字输入回退 |
| DPI 缩放不匹配 | MEDIUM | Profile 记录 + scale fallback + SetProcessDpiAwareness |

---

## 9. 审查记录

| 轮次 | 结果 | FATAL | HIGH | MEDIUM |
|------|------|-------|------|--------|
| 第一轮（初始设计） | NEEDS WORK | 0 | 5 | 7 |
| 第二轮（修正后） | NEEDS WORK | 3 | 2 | 4 |
| 第三轮（最终） | **PASS** | 0 | 0 | 3 (已修正) |

审查者：Principal Software Architect (Opus 4.8)

---

**批准后进入 writing-plans → 实施阶段。**
