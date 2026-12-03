# Mochi Brain 0.8.0 验证与交付报告

日期：2026-11-30，Asia/Shanghai。项目版本：`0.8.0`；协议状态：`0.1-draft`（未冻结）。本机验收环境：macOS 26.5.1（arm64）、Python 3.12.13、SQLite 3.51.3、uv 0.12.22。其他操作系统或 Python 版本尚未独立验收。

本报告对应 [逐项交付清单](brain-acceptance.md) 的软件交付验收证据，仅修改与打包 `mochi-brain/`，不修改 `mochi-body/` 源文件或环境，不把 Brain 单侧软件测试计入 Body 或真实模型质量。

## 1. 最终完整回归评测

命令：`.venv/bin/mochi evaluate --suite full --output-dir evaluation/releases/0.8.0`，退出码 `0`。

运行 ID：`20261130-145559-dfd92eea`（模式固定为 Mock，未发起真实模型或联网请求）。

- [自动报告](../evaluation/releases/0.8.0/20261130-145559-dfd92eea/report.md) · [JSON 与输入指纹](../evaluation/releases/0.8.0/20261130-145559-dfd92eea/report.json) · [JUnit](../evaluation/releases/0.8.0/20261130-145559-dfd92eea/junit.xml)
- [独立服务合成验收](../evaluation/releases/0.8.0/20261130-145559-dfd92eea/independent-services/brain-acceptance.json) · [Body 契约校验日志](../evaluation/releases/0.8.0/20261130-145559-dfd92eea/body_contract.log)

| 检查项 | 实测结果 |
|---|---|
| `fixed_local_suite` | 通过（`routing_accuracy=1.000`、`rag_hit_at_3=1.000`、`rag_mrr_at_3=1.000`、`negative_abstention=1.000`、`citation_validity=1.000`；含记忆轨迹与 5000 步状态游走） |
| `python_tests` | 通过：**521 passed，0 failed，0 errors，0 skipped**（保留 5 条第三方 SWIG `DeprecationWarning`） |
| `python_lint` / `python_format` | 通过（Ruff check 与 format check） |
| `frontend_build` / `frontend_tests` | 通过（Vite/TypeScript 构建通过；Node 测试 2/2 通过） |
| `network_restart` | 通过（本机 TCP 虚拟设备并发、音频取消、安全复位、重启持久化） |
| `body_network` | 通过（独立 `/ws/body` 鉴权、遥测、动作限幅、取消 ACK 屏障与超时断开） |
| `owner_network` | 通过（本机 Owner HTTP/CLI 资料管理、设备会话隔离与并发取消） |
| `wss_network` | 通过（真实 loopback TLS 1.2+ 与证书链/主机名验证） |
| `independent_services` | 通过（本机 HTTP 合成夹具分别验证 `asr`、`tts`、`asr+tts` 组合，3 次 LLM / 2 次 ASR / 4 次 TTS 调用，WAV 有效） |
| `body_contract` | 通过（46 项 JSON 向量、6 项 PCM 帧向量与修订清单一致；`contract_revision=sha256:524dddb46e8a98413031f38481544d4da6ffcf8696aeec02289121341cce2563`） |
| `inputs_unchanged` | 通过（运行前后全部源码、配置、协议、夹具与锁文件哈希未变） |

代码输入指纹：`abe5c4fec872568065d510851eabf2a823e55c99b979a3a3d16238e08955c3bf`。

## 2. 本轮新增定制能力（情感 Prompt 预设 + 分类型 RAG）

- **5 套情感风格预设与自定义表达 Prompt**（[app/persona/engine.py](../app/persona/engine.py) / 网页「情绪与人格」页）：支持 `healing`（治愈陪伴）、`lively`（元气活泼）、`study_buddy`（学习搭子）、`strict_assistant`（严谨助手）、`quiet_listener`（安静树洞）一键切换，并支持最多 400 字符的自定义表达 Prompt（显式约束仅影响语气风格，不能覆盖安全、隐私与事实准确性，兼容既有 SQLite 档案）。
- **4 类文档分区与 4 种 RAG 回答方式**（[app/rag/engine.py](../app/rag/engine.py) / 网页「私人知识库」页）：文档支持 `general` / `study` / `work` / `life` 分类导入、过滤与检索（已有 `library.sqlite3` 自动迁移 `category` 列；聊天支持 `学习知识库：` / `工作文档：` / `生活资料库：` 前缀）；RAG 回答支持 `extract`（本机原文摘录）、`strict_cite`（严谨引用总结）、`explain`（通俗口语讲解）、`quiz`（基于资料出题复习）及可选 300 字符自定义 RAG 提示词，所有外部生成仍严格遵守三道隐私闸门与 `[编号]` 引用校验。

## 3. Wheel 源码目录外离线验收

命令：`.venv/bin/python evaluation/wheel_check.py --wheel delivery/mochi_brain-0.8.0-py3-none-any.whl --output-dir evaluation/releases/0.8.0/wheel-check`，退出码 `0`。

原始结果：[wheel-check.json](../evaluation/releases/0.8.0/wheel-check/wheel-check.json)。

| 验收项 | 结果 |
|---|---|
| 打包完整性 | 通过；包含最新 `app/_web/` 网页产物（与 `simulator/dist/` 逐字节一致），不含 `.env*`、`.key`、`.sqlite3` |
| 离线独立安装 | 通过；使用已有缓存 wheelhouse 在临时目录建新虚拟环境离线安装，脱离源码目录导入 `app` |
| CLI 基础检查 | 通过；`mochi doctor`（`source_checkout=false`）、`mochi smoke`、`mochi schema` 均通过 |
| 独立进程运行 | 通过；启动 `mochi serve` 访问 `/` 返回内置网页，WebSocket 文本对话与隔离文档解析检索均通过 |
| 外部调用与隐私 | `real_api_calls=0`、`user_data_used=false` |

## 4. Brain ↔ Body 宿主机跨进程 WSS 互测与兼容性修复

在实测 Brain `0.8.0` 与相邻 Body 宿主机参考客户端（`body-host/0.1.0`，只读调用，未修改 Body 源码）跨进程 WSS 联调时，定位并修复了一项真实协议兼容性问题：网页模拟器专用的 `provider_services` 以及新增的 `prompt_style` / `custom_prompt` 仅对模拟器下发，在 `BodyAdapter.encode()` 与 `/ws/body` 服务端 `hello` 中均已过滤，并补充了回归测试 `test_native_body_omits_simulator_provider_services`。

新增上述功能后再次实测全部跨进程 loopback 场景（不可信 CA 拒绝、错误设备密钥拒绝、TLS + `body-hello` 绑定、1Hz `body_status` 与文字对话、动作意图安全抑制、`cancel` → `cancel_ack` 屏障、断线重连新 `session_id` / `session_epoch` 递增）均通过，详见 [Body 交接说明](BODY_HANDOFF.md)。此为宿主机无电机 Mock 互测证据，不代表协议冻结或实体硬件验收。

## 5. 本机诊断与真实 LLM 文字记录

离线运行 `mochi doctor`（零外部网络请求，`api_calls_made=0`）：

- `config/default.yaml`：`passed=true`，`provider_mode=mock`，`voice_input_available=true`、`voice_output_available=true`，SQLite FTS5 与前端构建检查通过。
- `config/llm-local.yaml` + `--env-file .env.llm.local`：`passed=true`，`provider_mode=llm`，`llm.model=qwen3.8-omni-flash` 已配置（`live_verified=false`，不发探针请求），未配置语音时 `voice_input_available=false`、`voice_output_available=false`。

指定真实 LLM（`qwen3.8-omni-flash`）的真实 HTTPS/SSE、Agent 与本机 WebSocket 文字对话已独立验证，详见 [真实 LLM 接入报告](llm-live-report.md)。本次 `0.8.0` 回归与打包未额外发送真实模型请求，也不将 Mock 回归替代模型质量评测。

## 6. 交付产物清单

`delivery/` 目录包含以下公开交付文件（完整校验摘要见 `delivery/SHA256SUMS.txt`）：

| 文件 | 说明 |
|---|---|
| `delivery/mochi_brain-0.8.0-py3-none-any.whl` | 带内置网页资源的 Python wheel（SHA-256：`ba3d26697e18000b8b2f29e04a2175ae09f9ccdf1744108d3d47498000df6134`） |
| `delivery/requirements.txt` | 从 `uv.lock` 导出的锁定运行依赖清单（SHA-256：`6fa0a734b894ce98a411ab9aa6b2305f69fc0449e82893cdbdcf13404c529a17`） |
| `delivery/mochi-brain-0.8.0-source.zip` | 便携源码与发布证据归档（含 `RELEASE-MANIFEST.json`，由 `scripts/build_release.py` 构建） |
| `delivery/SHA256SUMS.txt` | 上述全部交付文件的 SHA-256 校验和 |

源码包与 wheel 均按白名单构建，不包含私有 `.env.*`、密钥证书、`data/*.sqlite3` 用户数据、`.venv/`、缓存或 `node_modules/`。

## 7. 明确保留的边界与后续事项

以下事项不因 Brain `0.8.0` 独立软件交付完成而宣称完成：

1. **真实语音服务与声学验收**：独立 ASR/TTS 待提供配置后按 [Provider 文档](providers.md) 接入，并单独验收真人收音/放音、转写、音质、打断与端到端延迟；AEC、唤醒词与声调情绪识别未实现。
2. **模型与语义检索质量**：固定合成集使用本机字符哈希向量与原文摘录，不代表真实 Embedding/Rerank/Search 或开放域 LLM 回答质量；浏览器文件选择器与麦克风权限未通过无头自动化复核。
3. **Body 实体联调与协议冻结**：Body 协议仍为 `0.1-draft`（见 [body-readiness.json](../protocol/body-readiness.json)）；可达远程 WSS 部署、原版小智/Opus 网络互通、双方签署冻结及 ESP32 实体硬件安全验收均待后续独立完成。
