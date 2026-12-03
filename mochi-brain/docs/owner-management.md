# Body 资料的本机所有者管理

版本0.7.1，Phase7的软件补齐。现在无需伪装设备或修改固件，即可管理 `body:` 身份下的记忆、文档、历史和提醒。入口为本机HTTP与命令行；网页模拟器仍管理自己的虚拟身份，没有增加Body资料管理页面。

## 启用和身份绑定

默认 `owner.enabled=false`。可以使用 [owner-local.example.yaml](../config/owner-local.example.yaml)，或者在启动进程环境中设 `MOCHI_OWNER_ENABLED=true`。Body传输开关与管理开关互相独立，设备离线也可以管理数据。

在进程环境配置 `MOCHI_OWNER_KEYS`：JSON对象，键为准确的 `body:<设备标识>`，值为独立的32–128个可打印ASCII字符的高熵随机密钥。每个身份使用不同密钥，最多8个身份；所有者密钥必须与所有已启用Body设备密钥不同，复用会拒绝启动。该配置就是本机管理权限到设备数据的显式绑定，不是云账号登录或物理设备所有权证明。

凭据应由本机使用者生成并安全保存，不写入YAML、代码、URL或命令参数。服务器和管理CLI分别从自己的启动环境读取；不自动加载`.env`，不打印、返回或向设备发送密钥。更新绑定/密钥需重启服务。CLI禁用环境代理与重定向。

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
# 先在该进程环境安全设置 MOCHI_OWNER_KEYS，再启动：
.venv/bin/mochi serve --config config/owner-local.example.yaml
```

若Body同时启用，仍需另外设置 `MOCHI_BODY_KEYS`，其凭据只允许设备交互。Body原生hello不会获得管理令牌，也不能调用本机管理接口。`body:` 身份在模拟器票据入口仍被拒绝。

## 命令行操作

在独立终端中配置对应 `MOCHI_OWNER_KEYS`，使用JSON文件表达一项操作。完整字段见 [请求Schema](../protocol/owner-library-request.schema.json)，与现有记忆/知识操作共用模型、版本校验和外发限制。

例如保存 `list-memory.json`：

```json
{"op":"memory_list","status":"all"}
```

然后执行（替换为自己的设备ID）：

```bash
.venv/bin/mochi owner --device-id body:mochi-001 --request list-memory.json
```

CLI只访问 `127.0.0.1`，默认8000端口，服务使用其他本机端口时加 `--port`。成功时stdout输出包含device_id、op、data的JSON，失败退出码1；不会自动重试写操作。超时或连接中断后先查询最新状态，再决定是否重试。

操作例子：

| 目的 | 请求JSON |
|---|---|
| 提交记忆候选 | `{"op":"memory_add","key":"饮料","content":"我喜欢抹茶"}` |
| 确认候选 | `{"op":"memory_decide","id":"<列表中的UUID>","revision":1,"confirm":true}` |
| 修改记忆 | `{"op":"memory_edit","id":"<UUID>","revision":2,"content":"我喜欢红茶"}` |
| 删除记忆 | `{"op":"memory_delete","id":"<UUID>","revision":3}` |
| 文档列表 | `{"op":"document_list"}` |
| 本机知识查询 | `{"op":"knowledge_query","query":"充电接口"}` |
| 删除文档 | `{"op":"document_delete","id":"<UUID>","version":1}` |
| 会话列表 | `{"op":"history_list"}` |
| 删除会话 | `{"op":"history_delete","id":"<UUID>"}` |
| 提交提醒 | `{"op":"reminder_add","title":"休息一下","due_at":"<未来的带时区ISO时间>"}` |
| 确认提醒 | `{"op":"reminder_confirm","id":"<UUID>"}` |
| 取消提醒 | `{"op":"reminder_cancel","id":"<UUID>"}` |

revision/version必须来自当前列表；编辑记忆会回到候选状态，需要重新确认。提醒先为pending，确认后为active；当前设备通知是文字，尚无语音提醒或Body专用提醒ACK事件。到期后可由所有者发送 `reminder_ack` 标为delivered；设备交互凭据不能代替所有者确认。

导入TXT/MD/PDF/DOCX，最大5MiB，复用原有隔离解析器：

```bash
.venv/bin/mochi owner --device-id body:mochi-001 --file /absolute/path/notes.pdf
# 同名替换须提供当前版本：
.venv/bin/mochi owner --device-id body:mochi-001 --file /absolute/path/notes.pdf --expected-version 1
```

命令行文件导入默认禁止外发。需要调整单文档外发权限时使用 `document_permission`；全局许可仍须独立启用，Owner凭据不会绕过它。`--request`与`--file`只能选择一个；`--expected-version`只适用于`--file`。

## HTTP契约

仅限loopback客户端，Host必须为localhost/127.0.0.1/::1，带Origin时必须同源；拒绝任何query。每个请求使用 `Authorization: Bearer <该设备独立的owner key>`。密钥错误、无绑定或试图使用Body密钥返回401。未启用返回404；非本机或跨源返回403。

| 入口 | 请求 | 成功结果 |
|---|---|---|
| `POST /api/owner/{body:device-id}/library` | LibraryRequest JSON，最多64KiB | `{device_id,op,data}` |
| `POST /api/owner/{body:device-id}/import` | raw binary，最多5MiB；X-Document-Name为UTF-8文件名的URI编码；可选X-Document-Version、X-Allow-External=true/false | `{device_id,op:"document_import",data}` |

认证在读取正文之前进行。错误只返回固定类别，不回显私密输入、密钥或供应商正文。无效JSON/文件元数据422、超限413、版本冲突/记录不属于该设备/权限策略拒绝409、同设备已有管理任务409、整体20秒截止408、服务失败/关闭503。

这是管理API，可返回当前授权设备的私密资料；不会将正文写入Trace。HTTP成功表示操作已完成，文件导入返回的是最终结果，区别于旧模拟器文件上传的异步queued响应。

## 在线一致性

每个授权设备同时只接受一项管理任务，不同设备独立进行。记忆确认/编辑/删除、历史删除、文档导入/删除/撤权前，会取消目标设备正在使用这些资料的回复/录音，清空该设备Agent工作上下文。正在进行的管理操作结束前，新文本/新录音返回library_maintenance，客户端之后用新Turn ID重试。

Body原有取消屏障继续生效：旧音频/动作须由Body实际停止并ACK，未ACK不会启动新轮次，默认2秒后断线。设备的心跳、遥测、安全事件和取消回执仍正常处理。删除资料不会变成硬件动作或清除硬件安全锁。

请求取消、超时和服务关闭会停止管理任务并释放占用，再关闭数据库。已提交的同步数据库操作不能因客户端丢失响应而回滚；所以写操作没有自动重试。数据仍保存在原library.sqlite3并按body:身份隔离，没有新数据库或中间件。

## 验证与边界

新增ASGI测试覆盖认证/跨设备/离线管理、候选确认与版本冲突、四格式导入、提醒确认、错误脱敏、外发限制、在线上下文撤销、并发/取消/超时/关闭和CLI行为。

真实TCP评测 `evaluation/owner_network.py` 自动生成临时凭据和数据库，实际调用HTTP、CLI子进程与合成Body WebSocket，验证管理后的记忆/文档可被该设备查询、删除时停止旧回复、进程重启后确认记忆保留且删除文档不恢复。完整评测已加入该项，不依赖真实硬件或付费API。

本机所有者管理不会完成双方协议冻结、WSS部署、Opus互通、物理传感器证明或硬件联调。这些项目仍保留为未完成，见 [Body待确认清单](../protocol/body-readiness.json)。

## 0.7.2 HTTPS补充

服务器启用TLS时，Owner CLI可用--tls-ca或--https连接固定127.0.0.1，强制验证链与主机名。原明文HTTP命令仍适用于本机HTTP服务。详见 [TLS配置](tls.md)，不自动修改系统信任或降级。
