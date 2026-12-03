# 已配置的真实文字模型

版本0.7.3。已用用户指定的 `qwen3.8-omni-flash` 和服务地址完成真实SSE、Agent及WebSocket文字对话验证。当前只接入LLM，ASR/TTS尚未配置；默认Mock模式仍保留。

请求地址由提供的base URL补齐为：

```text
https://maas.qianwenaiapi.com/compatible-mode/v1/chat/completions
```

密钥只保存在本机 `.env.llm.local`，权限0600，已被.gitignore排除。不写入YAML、源码、网页、Trace或测试报告；程序默认不扫描或自动加载此文件。

## 启动真实文字对话

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
.venv/bin/mochi serve --config config/llm-local.yaml --env-file .env.llm.local
```

打开 `http://127.0.0.1:8000/`。页面显示LLM API，回复来源标为API。麦克风和语音输出不可用，并明确说明语音尚未配置；后端也拒绝该模式的录音，文字消息即使带speak=true也不调用Mock TTS。

若要继续使用完整模拟流程，使用原默认配置启动，不加env-file即可。模型调用失败会显示错误，不自动切回Mock。

`config/llm-local.yaml` 设置mode=llm、单次Provider总时限30秒、自动重试0次、短回复偏好；只替换LLM适配器，不读取其他模型服务的环境配置。原http模式仍要求ASR/LLM/TTS三套完整配置，没有放宽原验证规则。

## 配置与数据范围

私有文件只需三项MOCHI_LLM_URL、MOCHI_LLM_MODEL、MOCHI_LLM_API_KEY。不要把密钥填写到公开示例中。更改配置后重启服务。

--env-file仅显式用于serve、owner或check-llm。解析器只接受MOCHI_变量赋值和注释，不执行shell、变量展开或命令替换；拒绝重复/错误格式、过大文件和非owner-only权限。真实进程环境优先于文件，文件值参与原YAML/环境配置优先级。

当前文字对话、人格提示与当前连接中允许的工作上下文会发送到指定LLM服务。长期记忆和私人文档的外发开关继续为false；记忆/私人知识库查询仍走本机检索，不因启用LLM而自动外发。真实验证只发送合成问候，没有使用已有用户档案或文档。

本轮仅验证指定服务按请求的模型参数提供文字响应，没有启用模型的音频或其他多模态能力。后续语音需要独立配置并验证ASR/TTS或新增相应适配。

## 显式连通性检查

以下命令会调用真实服务；使用合成短提示，不重试：

```bash
.venv/bin/mochi check-llm --config config/llm-local.yaml --env-file .env.llm.local
```

输出包含是否成功、请求模型、简短回复、服务返回的Token用量与耗时，不含密钥。模型服务计费和Token口径以供应商返回为准，不用字符数冒充真实账单。

完整的真实文字软件联测可以显式运行：

```bash
.venv/bin/python evaluation/llm_live.py --env-file .env.llm.local --output-dir /tmp/mochi-live-llm
```

它用临时数据库和本机WebSocket验证Agent回复标为API、调用次数及语音禁用；完成后清理测试进程和临时数据。普通pytest和mochi evaluate仍强制Mock或使用MockTransport，不调用真实服务，不把live脚本加入自动回归。

初次真实WebSocket结果见 `evaluation/live-llm/initial/llm-live.json`，该本机报告目录被版本控制排除。完整交付记录见 [真实接入报告](llm-live-report.md)。
