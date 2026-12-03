# Phase 2 真实测试报告

日期：2026-11-28（Asia/Shanghai）。测试对象：本机源码启动的 FastAPI 服务与构建后的 React 网页；所有模型调用仍为 Mock。

## 环境与依赖

复用 Python 3.12.13、本机现有 Homebrew Node 22.22.1，未替换系统默认 Node 16、修改上层 CAD 环境或增加系统服务。本轮新增 websockets 16.1.1、React/React DOM 19.3.1、TypeScript 5.9.3、Vite 8.4.0，精确依赖见 uv.lock / simulator/package-lock.json。

## 自动化结果

| 检查 | 真实结果 |
|---|---|
| pytest | **102 passed，0 failed，0 warning**；JUnit 见 evaluation/phase2-junit.xml |
| Ruff check | All checks passed |
| Ruff format check | 通过 |
| TypeScript noEmit | 通过（前端 build 的首步） |
| Vite production build | 通过，生成本地 dist/index.html 与静态资源 |
| 基础 smoke | 通过；文本 1 次 Provider 调用，触摸 0 次，处理失败 0 次 |
| uv sync --locked --offline | 通过 |
| 独立真实 TCP HTTP + WS | 页面 200，health phase=2；完成握手、触摸、文本、动作完成回执和安全停止拒绝；观测 35 条下行帧 |

原有 82 项基础测试全部保留。本轮 20 项新增测试通过真实 ASGI WebSocket 端点验证：文本/Turn ID、触摸不调用模型、动作回执与互斥、Provider 异常脱敏和恢复、重复事件、新轮取消旧轮、用户打断及过期打断、安全锁存与恢复、低电量、身份/缺失字段/GPIO/过期事件拒绝、超长与二进制帧关闭、错误 JSON 后恢复、重连隔离、双会话统计隔离、跨 Origin 拒绝、票据一次性/有效期和有界发送队列。

真实网络检查由 `evaluation/phase2_smoke.py` 启动独立 Uvicorn 子进程，经 httpx 和 websockets 客户端通信，最终停止自己创建的进程。JSON 结果位于 `evaluation/phase2-smoke.json`，服务过程位于 `evaluation/phase2-server.log`。

## 浏览器实际操作

- 网页自动注册并连接；显示设备在线和 Provider 调用 0。
- 点击摸头后表情变笑眼，调用次数不增加；发送问候后收到标明 [Mock] 的文本，调用次数增加。
- 点击摇尾后收到下行动作，出现尾巴动画；协议记录包含 action_result 和 action_completed。
- 安全停止开关使互动与聊天禁用；温度滑块调到 60°C 自动锁存停止，降到 15°C 后仍保持停止，显式关闭才恢复。
- 断开后页面显示离线，手动连接生成新 Session ID；服务实际停机时页面进入退避重连，服务恢复后自动回到在线。
- 检查了 390 px 窄屏布局，DOM clientWidth 与 scrollWidth 均为 390，无页面横向溢出；检查后已清除测试 viewport override。
- 最终界面截图保存为 `evaluation/phase2-preview.jpg`。截图中表情、耗时和计数来自当时的模拟会话，不是模型质量或语音性能结果。

## 边界

当前固定规则表情不是情感引擎，Mock 回复不是真实知识回答。没有启用麦克风、扬声器、真实语音生成、Opus 网络播放、情感连续变量、人格编辑、长期记忆、RAG 或提醒调度。

Phase 2 已验证的是文本任务取消和会话隔离；实际语音打断、AEC、播放缓冲、带 Turn ID 的二进制音频以及真实 ESP32 互操作仍待后续实现。模拟安全阈值不是 Body 硬件规格。协议保持 0.1-draft，尚未双方确认冻结。

Phase 1 报告继续保留作为历史记录；当前能力以本报告、README 和 Phase 2 操作说明为准。

验证结束后已关闭本轮创建的临时服务；使用时按 README 在终端运行 `mochi serve`，再打开本地模拟器。
