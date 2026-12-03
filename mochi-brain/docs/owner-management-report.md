# 0.7.1 本机所有者管理测试报告

日期：2026-11-29，Asia/Shanghai。范围：Brain侧Body身份的资料管理、在线一致性与回归；没有修改Body项目或使用实体硬件。

版本0.7.1已安装到原独立环境；`uv sync --offline --locked --python python3.12`成功，无新增运行依赖。Body传输、所有者管理和动作开关均保持默认关闭。

## 最终完整运行

命令：`.venv/bin/mochi evaluate --suite full`，实际退出码0。

运行ID：`20261129-215433-d49e6ce4`。

[完整报告](../evaluation/runs/20261129-215433-d49e6ce4/report.md) · [JSON与逐文件指纹](../evaluation/runs/20261129-215433-d49e6ce4/report.json) · [JUnit](../evaluation/runs/20261129-215433-d49e6ce4/junit.xml) · [所有者TCP结果](../evaluation/runs/20261129-215433-d49e6ce4/owner-network/owner-network.json)

| 检查 | 实际结果 |
|---|---|
| Python | **385 passed，0 failed/error/skipped，5 warnings**；pytest 8.91秒 |
| 本轮新增 | 33项Owner认证、资料管理、并发及生命周期测试 |
| Node | 2项通过，无失败/跳过 |
| 前端 | TypeScript/Vite生产构建通过 |
| Ruff | check与format --check通过，最终检查108个Python文件 |
| 原固定集 | 路由、检索、记忆轨迹与5000步状态游走继续通过 |
| 原虚拟设备TCP | 语音/陪伴/资料合同、4设备32轮、3次语音取消、安全重连与进程重启通过 |
| 原生Body合成TCP | 鉴权、PCM上限/播放ACK、动作限幅、取消ACK与超时、重连和上下文变化拒绝通过 |
| Owner TCP | 离线HTTP管理、真实CLI子进程、设备/所有者凭据隔离、跨设备隔离、合成Body查询、在线删除撤销与重启持久化通过 |
| 输入一致性 | 运行前后源码、协议JSON、夹具、配置与锁文件指纹一致 |

输入SHA-256：`d8807fe99d65aba49e143722e469e3fe1e7fca6e548f250fdb01b917c5eea478`。原始日志保留第三方SWIG的5条DeprecationWarning，没有将其隐藏或宣称零警告。

## 本轮关键行为

- 独立的MOCHI_OWNER_KEYS精确绑定body:设备身份；与启用的Body密钥复用会拒绝启动。
- 同源且loopback的管理HTTP、固定本机地址的CLI；不自动加载.env，不使用代理/重定向，不在URL/正文/输出中放凭据。
- 无需设备在线即可确认记忆、导入TXT/MD/PDF/DOCX、管理历史和提醒；沿用原版本冲突及外发权限策略。
- Body设备凭据不能管理资料，其他设备的Owner密钥不能读取或修改该身份记录。
- 相关资料修改会取消在线回复/录音并清空工作上下文；管理时新轮次被拒绝，但心跳/安全/取消回执继续运行。
- 每设备同时一项任务；超时、请求取消和服务关闭均释放占用并取消任务。

初始专项测试有两处断言与原业务合同不一致：知识来源字段实际为sources，提醒确认后状态实际为active；核对原实现后修正了夹具断言，未改写既有业务语义。

第一轮完整回归383项通过后，复核发现“新轮次等待旧轮清理期间，Owner开始管理”的交错窗口。已在文本与语音的新轮次实际启动前再次检查管理状态与连接状态，并增加两项控制交错顺序的测试。最终385项完整回归通过；前一轮报告保留为历史，不作为最终源码证据。

TCP夹具使用临时数据库与随机凭据。它先离线添加并确认记忆、导入文档，再由同一body:身份通过真实WebSocket查询；流式回复期间删除文档后收到cancel并确认，后续查询不再返回已删内容。重启同一临时数据库后，已确认记忆仍可由Owner及Body查询，删除文档不会恢复。所有夹具服务进程均按生命周期停止。

## 使用与边界

操作说明见 [本机所有者管理](owner-management.md)，配置见 [owner-local.example.yaml](../config/owner-local.example.yaml)，请求格式见 [Owner Library Schema](../protocol/owner-library-request.schema.json)。CLI文件导入默认禁止外发；写请求没有自动重试。

本轮提供HTTP/CLI，没有新增Body资料管理网页、云账号登录、硬件所有权证明、语音提醒或Body专用提醒ACK事件。所有模型仍为Mock，本轮未运行真实API、浏览器GUI、声学或实体安全试验。双方协议冻结、WSS/Opus互通和实体Body联调仍待完成；[待确认清单](../protocol/body-readiness.json)继续明确保留false项。
