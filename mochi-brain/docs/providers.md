# Provider 接口与 API 配置

默认 `provider.mode: mock` 不访问模型或搜索服务。Mock ASR 返回固定转写，Mock TTS 每句输出 300 ms 静音，Mock LLM 返回固定分块文本；这些结果不代表模型质量。

## HTTP 适配合同

显式选择 `provider.mode: http` 后，ASR、LLM、TTS 分别使用独立配置的服务，没有默认付费供应商。

| 能力 | 请求 | 当前响应合同 |
|---|---|---|
| LLM | Chat Completions JSON，stream=true，可带 function tools / JSON Schema | SSE data JSON，choices[0].delta、工具参数分片、usage、最终 [DONE] |
| ASR | 本轮 PCM 在内存封装 WAV，以 multipart file / model / language 上传 | JSON text 字段 |
| TTS | model / voice / input / response_format=pcm | 24 kHz、mono、s16le raw PCM；audio/pcm 或 application/octet-stream |

使用 HTTPX 异步上下文管理器关闭流和连接；ASR 不在磁盘写临时声音，取消会释放客户端资源。适配器限制输入/响应预算，错误使用固定类别，不回显供应商正文。

参考公开的 [Chat Completions 合同](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)、[Transcription](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create) 与 [Speech](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create)。具体供应商必须支持这些字段与 PCM 格式；其他协议通过新增 Provider 适配。

## 显式启用

必要的环境变量名称见 `.env.example`：

```text
MOCHI_LLM_URL / MOCHI_LLM_MODEL / MOCHI_LLM_API_KEY
MOCHI_ASR_URL / MOCHI_ASR_MODEL / MOCHI_ASR_API_KEY
MOCHI_TTS_URL / MOCHI_TTS_MODEL / MOCHI_TTS_API_KEY / MOCHI_TTS_VOICE
```

URL 必须是完整方法地址，例如 `/v1/chat/completions`，而非仅 base URL。分别选择模型、密钥和 TTS voice 后，再设置 `MOCHI_PROVIDER_MODE=http` 或 YAML 中的 provider.mode。可按服务速度调整 provider.timeout_s，例如 20 s；单轮回复由 turn_timeout_s 控制，默认 60 s，最大 120 s。

地址/模型缺失会在启动时失败；key 可为空以适应自有本地服务。仅接受 HTTPS 或 loopback HTTP，不接受 URL 凭据/查询参数。密钥从环境读取，排除于公开配置、URL、前端和 Trace。

配置优先级为内建默认值 < 显式 YAML < 选定环境变量。程序不自动读取 `.env`，不扫描环境中的其他密钥，不自动挑选供应商或静默降级成 Mock 冒充真实结果。

HTTP 工厂默认替换 ASR / LLM / TTS。Phase 5 可额外配置 Embedding / Rerank / Search，未配置的能力保留明确标记的 Mock；实时查询不会使用 MockSearch 充当真实联网。合成语音夹具仅在 Mock 模式启用；HTTP 录音由用户点击后发送到已配置的 ASR 服务。

## Phase 5 可选检索适配合同

在 `provider.mode: http` 下，可分别配置 `MOCHI_EMBEDDING_URL/MODEL/API_KEY`、`MOCHI_RERANK_URL/MODEL/API_KEY`、`MOCHI_SEARCH_URL/MODEL/API_KEY`。URL 和 MODEL 只填写一个时拒绝启动。密钥仅从环境读取；不接受带凭据、查询参数或 fragment 的地址。

| 服务 | 请求 | 响应 |
|---|---|---|
| Embedding | `{model,input:[text,...]}` | `{model,data:[{index,embedding:[float,...]},...]}`；按 index 还原顺序，校验数量、有限值、非零向量与维度 |
| Rerank | `{model,query,documents:[text,...]}` | `{items:[{index,score},...]}`；索引不得重复或越界 |
| Search | `{model,query,limit}` | `{hits:[{title,url,snippet},...]}`；数量、文本长度与 URL scheme 有限校验 |

这是本项目要求服务实现的 HTTP 合同，不声明任意供应商 SDK 即插即用。JSON 响应最多 16 MiB，调用仍走 ProviderPolicy 的超时、重试和元数据统计。测试使用 MockTransport，没有真实服务请求。

文档外发需同时满足全局许可、文档许可与显式查询选择；本机检索会在远程 Rerank 之前检查权限，私人资料不会为精排而绕过外发约束。长期记忆外发有独立默认关闭开关；详见 [Phase 5](phase5.md)。

## 调用策略与统计

所有六类能力经过 Providers / ProviderPolicy：每调用共享总 deadline，默认 3 s，含重试等待；默认重试 1 次，配置最多 3 次。401 等永久错误不重试；429、5xx、传输错误可归为 ProviderUnavailable。输出过任何流式块后不重放，ASR 输入也不重放。提前退出流使用 aclosing，取消向上传播。

CallRecord 在内存保留最近 1000 条服务、Trace、状态、尝试数、耗时和可得用量。Mock Token 是字符数估算，HTTP LLM 使用供应商返回值，缺少 usage 时不伪造账单。界面计数是观测数据，不提供费用计算。

当前 HTTP 测试使用 httpx.MockTransport 验证 SSE/工具分片、usage、WAV、PCM、错误分类和密钥排除；没有真实供应商调用或付费请求。适配器配置完成后仍需单独进行真实服务联调并记录结果。

## 仅接入 LLM 与独立启用服务（0.8.0）

`provider.mode: llm` 默认只使用 LLM；`http` 仍要求 ASR、LLM、TTS 三项。0.8.0 可在 LLM 模式逐项启用真实服务：

```yaml
provider:
  mode: llm
  additional_http_services: [asr, tts]
  timeout_s: 30
  max_retries: 0
```

也可只选 `[asr]` 或 `[tts]`；检索服务使用 `embedding`、`rerank`、`search`。选择项不得重复，选中服务缺少 URL/MODEL 时拒绝启动，未选择的环境配置不触发调用。每项服务使用各自的 API_KEY；TTS 还要求 VOICE。完整模板见 `config/services.example.yaml`。用户尚未提供独立 ASR/TTS 配置，当前 `config/llm-local.yaml` 不启用语音。

`--env-file` 显式加载权限 0600 的本机 MOCHI 变量文件，不执行 shell，既有环境值优先。不要把私有配置复制到公开模板。真实文字配置与已有验证见 [LLM 接入说明](llm-live.md)。远程 LLM 模式下，未配置的语音方向在运行时与界面分别禁用；Mock 模式才允许静音夹具。长期记忆与文档外发许可继续默认关闭。

```bash
.venv/bin/mochi doctor --config config/llm-local.yaml --env-file .env.llm.local
# 以后填写独立语音配置并启用时：
.venv/bin/mochi doctor --config config/services.example.yaml --env-file .env.services.local
.venv/bin/mochi serve --config config/services.example.yaml --env-file .env.services.local
```

`doctor` 只检查配置、网页资源、FTS5 及已启用身份配置，不发 API 请求；`live_verified: false` 明确表示没有验证服务连通性。每个新供应商仍须核对请求/响应合同；返回 MP3/Opus、不同采样率或自有 WebSocket 协议时需要增加适配器，不能仅换 URL。

完整回归新增 `evaluation/brain_acceptance.py`：启动本机 HTTP 服务夹具，分别验证 ASR-only、TTS-only、ASR+TTS 的 WebSocket→Provider→PCM/播放 ACK 链路。其固定文本与静音明确标为合成测试，不代表识别、音质或模型效果。
