# 开源调研与复用记录

调研日期：2026-11-27。以下均为项目原始仓库或官方资料；记录的是查阅时的 main/master，不作为冻结的硬件兼容版本。Body 联调前需锁定上游 commit 并重跑互操作测试。

| 项目 / 资料 | 许可证 | 本项目采用范围 | 选择原因与限制 |
|---|---|---|---|
| [xiaozhi-esp32](https://github.com/78/xiaozhi-esp32)、[协议说明](https://github.com/78/xiaozhi-esp32/blob/main/docs/websocket.md)、[通信实现](https://github.com/78/xiaozhi-esp32/blob/main/main/protocols/websocket_protocol.cc) | [MIT](https://github.com/78/xiaozhi-esp32/blob/main/LICENSE) | 对照 hello / JSON + Opus 思路；独立实现 v1/v2/v3 二进制帧格式 | 优先适配成熟设备生态；当前没有移植固件或完整服务端，不能称为即插即用兼容 |
| [Pipecat](https://github.com/pipecat-ai/pipecat)、[frame 定义](https://github.com/pipecat-ai/pipecat/blob/main/src/pipecat/frames/frames.py) | [BSD-2-Clause](https://github.com/pipecat-ai/pipecat/blob/main/LICENSE) | 参考数据帧、控制帧、可中断处理的分层思想；无直接运行依赖或源码复制 | 有助于后续实时语音设计；个人项目先使用 asyncio 小接口，避免一次引入整个框架 |
| [FastAPI](https://github.com/fastapi/fastapi)、[lifespan 官方文档](https://fastapi.tiangolo.com/advanced/events/) | [MIT](https://github.com/fastapi/fastapi/blob/master/LICENSE) | 作为直接依赖；应用工厂与 lifespan 管理服务资源 | 统一后续 HTTP/WS 服务与类型校验 |
| [LightRAG](https://github.com/HKUDS/LightRAG) | [MIT](https://github.com/HKUDS/LightRAG/blob/main/LICENSE) | 研究可插拔模型与检索系统组织；本轮不集成 | 其图检索不适合作为本项目第一版默认；先实现 SQLite/FTS5 + FAISS 的较小闭环 |
| [Python asyncio 文档](https://docs.python.org/3.12/library/asyncio-task.html) | Python 官方文档许可证，具体见其版权页面 | 遵循取消传播、等待和超时语义 | 标准库足以支撑本轮；不引入队列中间件 |

本轮没有 vendoring、复制第三方业务源码或图片素材；协议帧是根据公开格式独立编写的结构打包代码。依赖安装包各自携带许可证，后续若实际复制第三方代码或分发二进制，应保留相应版权及许可声明。未选用现有 Body 设计图片作为本轮新素材。

## Phase 4 补充（2026-11-28）

| 资料 | 许可证 / 复用范围 | 采用原因与限制 |
|---|---|---|
| [pytransitions/transitions](https://github.com/pytransitions/transitions) | MIT；参考状态、守卫与事件转换设计，无复制源码、无新增依赖 | 当前只有 10 个状态，采用显式优先守卫足够，便于测试安全停止不可被场景覆盖 |
| Mehrabian & Russell 1974，[The Basic Emotional Impact of Environments](https://journals.sagepub.com/doi/abs/10.2466/pms.1974.38.1.283) | 学术来源，仅参考维度化描述思路，未复制量表或论文图表 | 本项目五变量与规则是工程设计，不是经过验证的 PAD 心理模型，也不用于判断用户的真实心理状态 |

本阶段自主行为不依赖 LLM；标准库 asyncio、heapq、random 和 sqlite3 足够支持连接内定时、优先队列、低频随机请求和标量保存。没有为本阶段引入状态机框架、调度服务或数据库服务。

## Phase 5 补充（2026-11-29）

| 项目 / 一手资料 | 许可证与采用范围 | 选择与限制 |
|---|---|---|
| [SQLite FTS5](https://www.sqlite.org/fts5.html) | SQLite 公有领域；标准库 SQLite 的真实 FTS5 表与 BM25 | 本机小规模全文检索，中文按字符/双字预分词，无独立搜索服务 |
| [FAISS](https://github.com/facebookresearch/faiss) | MIT；直接依赖 faiss-cpu，使用 IndexFlatIP | 数据保存在 SQLite，查询时从有效记录重建内存索引，不加载不可信索引文件；本轮基础向量为哈希夹具 |
| [RRF 原始论文](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf) | 学术来源；独立实现排名融合公式，无论文图文复制 | k=60 合并稀疏与向量排序；未将论文中的效果数值当作本项目结果 |
| [PyMuPDF](https://pymupdf.readthedocs.io/en/latest/) | 包声明为 AGPL-3.0 / Artifex 商业双许可；直接依赖解析 PDF | 本轮用于个人本机项目，未分发打包服务；独立短进程执行解析，不移植其源码 |
| [python-docx](https://github.com/python-openxml/python-docx) | MIT；直接依赖读取 DOCX 段落与表格 | 不执行宏，不渲染 Word 页面；先检查压缩包解压大小 |
| [Mem0](https://github.com/mem0ai/mem0) | 仅调研记忆 CRUD 与按用户组织的设计；没有复制源码或引入依赖 | 本项目选用更小的显式陈述→候选→人工确认流程，不自动把模型提取结果当作事实 |
| [MCP Tools 规范，2025-03-26](https://modelcontextprotocol.io/specification/2025-03-26/server/tools) | 按公开 JSON-RPC 工具消息独立实现适配桥 | 复用现有设备入口与工具注册，不声称提供标准 HTTP/stdio Server 传输 |

安装包的实际许可标识由本机 dist-info 元数据核对：faiss-cpu 1.16.0（MIT）、PyMuPDF 1.28.2（上述双许可）、python-docx 1.2.0（MIT）、lxml 6.2.0（BSD-3-Clause）。NumPy 2.5.5 的分发包包含 BSD-3-Clause、0BSD、MIT、Zlib 与 CC0-1.0 等许可声明。依赖版本及哈希见 uv.lock；未将第三方源码复制进 app。

## Phase 7 补充（2026-11-29）

再次对照小智官方 WebSocket 文档和 C++ 实现（上表链接），仍是查阅当时 main，未固定上游 commit，未声明 Opus 实机兼容。其请求头约定用于设备鉴权入口的设计参考；没有复制小智业务源码。

同一用户项目的 mochi-body 仅作只读核对。Brain 保存了5份管理协议 Schema/示例/GATT 的明确参照副本，原路径、SHA-256和漂移检查结果见 evaluation/phase7-body-audit.json。这些副本不修改 Body 原件，不是 Brain 对 Body 固件实现或安全标定的背书。

## TLS补充（2026-11-29）

对照[Python 3.12 ssl](https://docs.python.org/3.12/library/ssl.html)、[Uvicorn官方配置](https://uvicorn.dev/settings/)及[已锁定0.54.0配置实现](https://raw.githubusercontent.com/Kludex/uvicorn/0.54.0/uvicorn/config.py)。直接使用标准库SSLContext和Uvicorn上下文工厂，无复制上游业务源码或新增服务。Python许可沿用标准库，Uvicorn的本机元数据为BSD-3-Clause。

测试证书由现有OpenSSL 3.6.1生成，私钥只留在临时目录；没有安装工具、修改系统CA或将证书样例误称为正式部署。
