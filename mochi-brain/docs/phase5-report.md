# Phase 5 真实测试报告

日期：2026-11-29，Asia/Shanghai。范围：本机记忆、文档检索、工具桥、持久提醒及虚拟设备闭环。没有真实付费模型、真人声学或实体 Body 验收。

## 结果

| 检查 | 实际结果 |
|---|---|
| pytest 全量 | **251 passed，0 failed，5 warnings**，最终一次 4.93 s |
| Phase 5 新增测试 | 65 项：记忆 18、RAG/解析/隐私 24、Provider/上下文 12、WebSocket 9、独立提醒 2 |
| Node Worklet 回归 | **2 passed**，16 kHz / 48 kHz 分帧 |
| TypeScript / Vite | noEmit 检查与生产构建通过，版本 0.5.0 |
| Ruff | check / format --check 通过；86 个 Python 文件 |
| 环境锁定 | uv sync --locked --offline 通过；仅修改 Brain 独立环境 |
| 基础 smoke | provider_calls=1，touch_provider_calls=0，handler_failures=0 |
| Phase 5 真实 TCP | HTTP 页面、带能力令牌的 PDF 上传、WS 管理/聊天/重连/删除闭环通过，121 个收到帧 |
| Phase 4 TCP 回归 | 人格、情绪衰减、勿扰、动作范围取消、重连恢复通过，health.phase=5 |
| Phase 3 TCP 回归 | 合成 PCM→VAD→Mock ASR→Agent→分句 TTS→6 帧静音 PCM→ACK 通过，health.phase=5 |

原始记录：`evaluation/phase5-junit.xml`、`phase5-smoke.json`、`phase5-server.log`。前两个阶段的网络回归继续输出到 `phase4-smoke.json` 与 `phase3-smoke.json`；其中 health=5 表示在第五阶段服务上运行原合同。

5 条 warning 均为第三方 SWIG 绑定导入时的 DeprecationWarning，涉及 SwigPyPacked、SwigPyObject、swigvarlink 的 `__module__` 属性；没有将它们隐藏或写成零警告。它们没有导致测试失败。

## 已验证的关键行为

- 明确用户陈述才提取为候选；候选不进入检索。去重、否定偏好冲突、确认后替换、编辑重新审核、旧 revision 拒绝均通过。
- 不同喜欢对象可并存；同主题冲突不擅自覆盖。原话摘录不是模型推断，失败或被打断的轮次不入库。
- SQLite 重开、设备隔离、来源会话关联、原文保留上限、按时间检索与上下文预算通过。删除会话删除衍生记忆；原始轮次自动淘汰不会自动删除已确认长期事实。
- 真实 PyMuPDF 与 python-docx 读取 PDF/DOCX，Markdown/TXT 解析、表格、页码/段落定位和重叠切块通过。扫描件无文字、非法 UTF-8、路径式文件名、超限文件及 DOCX 解压超限被拒绝。
- 解析短进程拒绝非法 PDF，并在 deadline 到期后被终止。解析失败/取消不覆盖旧版本。
- 真实 FTS5、FAISS IndexFlatIP、RRF 与来源读取通过；更新使旧切块/引用/向量失效，删除清理 FTS 和当前检索。
- 默认文档在远程 Embedding、Rerank、LLM spy 上均为零外发。允许外发的查询只包含许可文档；查询向量阶段撤权后，后续 Rerank/LLM 不继续接收文本。
- 远程 LLM 默认不接收长期记忆；之前本机记忆/文档工具的结果不会经工作上下文外发。明确开启长期记忆外发时仍受上下文预算约束。
- API 答案有长度与引用编号校验，超限立即关闭 Provider 流；这不等于生成内容忠实性已经验收。
- 上传要求当前 WS 能力令牌、Session 和同源；HTTP 入队与最终 WS 结果分离。无法从普通 JSON 上行伪造内部文件事件。
- 删除文档能取消正在等待的查询，并分别反馈旧请求取消、新删除完成；不会遗留客户端长期等待的无响应请求。
- 提醒先待确认再启用，持久化重开、到期、设备隔离、过期拒绝、勿扰延后、去重 ACK 通过。真实时钟与空闲快进分离。
- MCP 只读桥的初始化、工具发现、时间调用与写操作拒绝通过；没有开放独立公网或标准 HTTP/stdio MCP Server。

## 真实网络与浏览器

`evaluation/phase5_smoke.py` 使用独立 Uvicorn 子进程和临时数据目录，通过真实 localhost TCP 验证：成功聊天产生候选、确认后检索、上传合成 PDF、混合检索与引用读取、知识库聊天路由、原话会话记录、确认式持久提醒、MCP 时间工具、断线重连恢复以及删除后的检索失效。最后关闭子进程并清理评测目录。

浏览器采用另一个临时档案，实际完成：

1. 聊天「我喜欢薄荷绿」，出现待确认卡片；确认后检索能找到原话。
2. 粘贴并导入 `Mochi_演示笔记.md`，显示版本 1 与 3 个切块；查询「薄荷绿蝴蝶结」，得到带文件名、段落、字符范围和版本的本机原文摘录。
3. 查看原始聊天与用户摘录摘要；刷新后文档和已保存记录仍在本机。
4. 检查只读 MCP 工具，显示 time / weather / search / knowledge / memory 对应工具名称。
5. 通过「1 小时后」快捷时间生成待确认提醒，明确确认后变为等待提醒；随后取消。临时 SQLite 中的取消状态也已核对。

**浏览器验证限制：** PDF 文件选择器操作被中断，未完成浏览器文件上传及后续最终截图；不将这一步记作通过。PDF/DOCX 上传接口的 ASGI 测试和 PDF 真实 TCP 上传均已通过。没有进行手机断点验证，也没有采集真人麦克风输入。

临时浏览器服务进程已确认退出；仅含本轮合成数据的临时档案已核对并删除，测试提醒已取消。既有真实档案与上层 Body/CAD 未修改。`evaluation/phase5-upload-fixture.pdf` 是本轮自建合成测试资产。

## 仍需独立评测

基础向量为可复现哈希夹具，本机回答是原文摘录；本阶段验证了索引、权限和协议正确性，没有证明真实语义召回、Rerank 排序质量或 LLM 忠实性。可选 HTTP 合同只由 MockTransport / spy 检验，没有配置真实供应商密钥或发送付费请求。

扫描 OCR、复杂版式解析质量、大规模文档性能、真人收音与扬声器效果、独立 MCP Server 传输、真实 ESP32 与小智 Opus 联调不在本轮已验收范围。下一阶段是固定评测集与系统评测；通信协议仍为 0.1-draft，未与 Body 冻结。
