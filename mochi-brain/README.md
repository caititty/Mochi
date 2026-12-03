# Mochi Brain 0.8.0

可在 Mac 本地运行的 AI 陪伴宠物大脑：文字对话、语音流水线、模拟情绪与人格、记忆、私人知识库、提醒、自主行为和网页虚拟麻薯。采用 FastAPI 单体应用、SQLite、FAISS 和 React，不需要额外数据库服务。

Brain 独立软件交付已完成。指定 LLM 的真实文字调用已验证；独立 ASR/TTS 等待用户稍后提供配置，已通过合成服务的完整接口联测。Body 双方协议冻结与实体联调另行验收，不能算作已完成。详见 [逐项交付清单](docs/brain-acceptance.md) 与 [0.8.0 验证报告](docs/brain-0.8-report.md)。

## 当前 Mac 启动

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
# 零外部服务：
.venv/bin/mochi doctor --config config/default.yaml
.venv/bin/mochi serve --config config/default.yaml
```

打开 <http://127.0.0.1:8000/>。网页提供聊天、触摸、表情/摇尾预览、模拟电量/温度、打断、情绪/人格、记忆/知识库/提醒及 Trace。默认只监听本机。停止使用 Ctrl-C；数据保存在启动目录下的 `data/`，可用 `MOCHI_DATA_DIR` 指定固定绝对路径。

本机已有指定 LLM 的私有配置，可这样启动真实文字模式：

```bash
.venv/bin/mochi doctor --config config/llm-local.yaml --env-file .env.llm.local
.venv/bin/mochi serve --config config/llm-local.yaml --env-file .env.llm.local
```

私有配置不随安装包交付。程序不会自动读取 `.env`；私有文件要求权限 0600。`doctor` 不发 API 请求，配置通过不代表真实服务已验证。记忆与文档的外部处理默认关闭。

## 交付与安装

`delivery/` 包含带网页资源的 wheel、源码 ZIP、锁定的运行依赖及校验摘要。wheel 无需 Node，可在现有 Python 3.11–3.13 环境安装；本机实际验收版本为 Python 3.12.13 / macOS arm64。其他 Python/系统尚未独立验收。安装会按需获取依赖，单个 wheel 不包含第三方依赖。

```bash
# 在你选择的目录、使用已有 Python 和 uv：
uv venv .venv --python python3.12
uv pip install --python .venv/bin/python -r requirements.txt mochi_brain-0.8.0-py3-none-any.whl
.venv/bin/mochi doctor
.venv/bin/mochi serve
```

源码 ZIP 包含后端、已构建网页、前端源码、配置模板、协议、测试和本次发布证据，不包含密钥、用户数据库或虚拟环境。解压后：

```bash
cd mochi-brain-0.8.0
UV_CACHE_DIR=.cache/uv uv sync --locked --python python3.12
.venv/bin/mochi doctor
.venv/bin/mochi serve
```

前端仅在修改后需要重新构建：`sh scripts/simulator.sh install`、`sh scripts/simulator.sh build`。脚本复用已有 Node 22，不安装系统工具。网页已打入 wheel 和源码 ZIP。

## 能力与边界

- Agent 具有任务路由、人格/上下文注入、受权限约束的工具调用、流式输出、超时/取消、Trace 与用量记录；简单触摸和自主待机不调用 LLM。
- 五变量情绪可衰减与持久化；人格、偏好、场景独立；自主问候、眨眼、学习提示遵守冷却、勿扰和夜间规则。情绪是模拟状态。
- 长期记忆先候选确认，支持冲突、修改、删除、时间/重要性/向量检索；成功对话有本机会话记录与摘取式摘要。
- PDF / DOCX / Markdown / TXT 导入采用隔离解析；FTS5 BM25、FAISS、RRF、可选精排与版本化引用。默认提供本机证据摘录，外部处理另需授权。
- 明确时间的提醒先生成待确认项，确认后启用。例如「10分钟后提醒我喝水」；模糊时间使用管理表单。到期投递依赖 Brain 运行及设备连接。
- 语音具有 PCM/VAD、ASR、流式 LLM、分句 TTS、播放信用、Turn ID 与打断。ASR/TTS 可独立启用，配置模板与 HTTP 合同见 [Provider 文档](docs/providers.md)。
- 网页经正式设备网关接入。Body 另有独立身份、能力/遥测、动作回执与取消屏障；硬件保留最终否决权。LLM 只能请求白名单高层行为。

默认 Mock ASR 返回固定文本，Mock TTS 输出静音，Embedding 为字符哈希，Search 不联网；均不代表真实模型质量。当前未实现原版小智 Opus 网络互通、实际声学/AEC/唤醒词、自动声调情感识别或实体驱动。保留的 Opus 帧工具不等于音频编解码。当前 MCP 是设备范围只读工具桥，标准独立 MCP Server 留待需要时接入。

## 验证与资料

```bash
.venv/bin/mochi evaluate --suite full
# 无本机监听权限时可跑固定合成集；它不代替完整回归：
.venv/bin/mochi evaluate --suite local
.venv/bin/pytest -q
.venv/bin/ruff check app tests evaluation scripts
sh scripts/simulator.sh test
```

完整评测强制 Mock，另外使用本机 HTTP/TLS 服务夹具；每次保存独立 JSON/JUnit/日志与代码指纹。真实 LLM、ASR/TTS 质量、浏览器麦克风/扬声器和实体 Body 单列，绝不从合成测试推定通过。

- [架构](docs/architecture.md) · [参考项目与许可证](docs/references.md)
- [Provider 配置](docs/providers.md) · [真实 LLM 说明](docs/llm-live.md)
- [情绪、人格与编排](docs/phase4.md) · [记忆、知识与提醒](docs/phase5.md)
- [协议与 Schema](protocol/README.md) · [Body 交接](protocol/body-integration.md)
- [本机所有者管理](docs/owner-management.md) · [可选 HTTPS/WSS](docs/tls.md)
- [验收矩阵](docs/brain-acceptance.md) · [本次报告](docs/brain-0.8-report.md)
- [评测复跑](evaluation/README.md) · [Phase 1–7 历史报告](docs/phase7-report.md)
