# 微信桌面自动化工具包

基于 **pyautogui + OpenCV 图像识别** 的微信桌面端自动化脚本，支持 Windows 平台。

## 功能概览

| 文件 | 作用 |
|------|------|
| `send_message.py` | 发送文本消息到微信联系人 |
| `send_wechat_file.py` | 发送文件到微信联系人 |
| `wechat_search_template.png` | 搜索框识别模板图片（OpenCV 模板匹配用） |
| `requirements.txt` | Python 依赖清单 |

## 环境要求

- **操作系统**：Windows（依赖 win32gui/clipboard 等 Windows API）
- **Python**：3.7+
- **微信桌面客户端**：已安装并可通过 `weixin` 命令启动

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### 1. 发送文本消息

```bash
# 发送到默认联系人（文件传输助手）
python send_message.py "你好，这是一条测试消息"

# 发送到指定联系人
python send_message.py "张三" "你好张三，会议改到下午3点"

# 调试模式：检测当前状态和模板情况
python send_message.py detect

# 启用调试截图
python send_message.py --debug "张三" "你好"
```

### 2. 发送文件

```bash
# 发送文件到指定联系人
python send_wechat_file.py "文件传输助手" "D:\path\to\file.html"
python send_wechat_file.py "张三" "D:\report.pdf"
```

## 工作流程

1. **检测微信进程** → 没运行就启动（绝不杀进程）
2. **判断登录状态** → 搜索框存在 = 已登录；不存在则找绿色登录按钮点击
3. **定位搜索框** → OpenCV 模板匹配，最多重试 5 次
4. **粘贴发送** → win32clipboard 剪贴板 + Ctrl+V（支持中文，无乱码）

## 核心原理

```
截屏 → OpenCV 图像识别（找UI元素）→ pyautogui 模拟点击/按键 → win32clipboard 粘贴内容
```

- **登录检测**：HSV 颜色空间过滤找绿色"登录"按钮
- **搜索框定位**：模板匹配 `wechat_search_template.png`（TM_CCOEFF_NORMED，阈值 0.7）
- **中文输入**：`CF_UNICODETEXT` 格式写剪贴板 + Ctrl+V，粘贴前按 Shift 关闭输入法防乱码

## 让 AI Agent 调用

如果你是 AI Agent，可以直接用 subprocess 调用：

```python
import subprocess

# 发送消息
subprocess.run([
    "python", "send_message.py", "wechat", "文件传输助手", "任务已完成！"
], cwd="path/to/this/package")

# 发送文件
subprocess.run([
    "python", "send_wechat_file.py", "文件传输助手", "report.html"
], cwd="path/to/this/package")
```

## 注意事项

- ⚠️ 脚本运行时**需要屏幕处于可用状态**（不能锁屏/最小化远程桌面）
- ⚠️ 微信窗口标题必须为"微信"（中文），class 为 Qt51514QWindowIcon
- ⚠️ 微信主进程名为 `Weixin.exe`（不是 WeChat.exe）
- ⚠️ 不杀已有微信进程，安全第一
- ⚠️ 模板图片需与你的微信版本/分辨率匹配，如果搜索框样式变了，需要重新截取

## 各文件详细说明

### send_message.py（v8.0 可移植版）

主脚本。入口函数 `send_wechat(message, contact)`，完整链路：
- `is_wechat_running()` → 检测 Weixin.exe 进程
- `bring_wechat_front()` → 将微信窗口置顶
- `find_search_box()` → OpenCV 模板匹配定位搜索框
- `find_green_button()` → HSV 颜色检测绿色登录按钮
- `copy_text()` → win32clipboard 无乱码中文复制
- `send_wechat()` → 串联全流程

### send_wechat_file.py（可移植版）

文件发送脚本。入口函数：
- `ensure_wechat_ready()` → 启动+登录检测
- `open_chat(contact)` → 搜索并打开联系人聊天窗口
- `copy_file_to_clipboard(filepath)` → CF_HDROP 格式将文件写入剪贴板

### wechat_search_template.png

193×32 像素的搜索框截图，包含放大镜图标 + 灰色"搜索"文字 + 搜索栏背景。用 `cv2.matchTemplate` 在整个屏幕截图中匹配定位。

> 如果你的微信版本或显示缩放比例不同，可能需要重新截取这个模板。
