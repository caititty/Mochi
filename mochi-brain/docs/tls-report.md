# 0.7.2 HTTPS/WSS 测试报告

日期：2026-11-29，Asia/Shanghai。范围：Brain可选TLS监听、本机客户端证书验证、来源隔离与既有系统回归。只运行loopback，未修改Body项目、系统信任库或外部网络配置。

## 最终完整运行

命令：`.venv/bin/mochi evaluate --suite full`，实际退出码0。

运行ID：`20261129-221904-4d7f5095`。

[自动报告](../evaluation/runs/20261129-221904-4d7f5095/report.md) · [JSON及逐文件指纹](../evaluation/runs/20261129-221904-4d7f5095/report.json) · [JUnit](../evaluation/runs/20261129-221904-4d7f5095/junit.xml) · [TLS实测结果](../evaluation/runs/20261129-221904-4d7f5095/wss-network/wss-network.json)

| 检查 | 实际结果 |
|---|---|
| Python | **410 passed，0 failed/error/skipped，5 warnings**；pytest 8.69秒 |
| 本轮新增 | 25项绑定策略、SSLContext、加密私钥、客户端验证与来源隔离测试 |
| Ruff | check与format --check通过，113个Python文件 |
| 前端 | TypeScript/Vite生产构建、Node 2项测试通过 |
| 既有本机评测 | 固定路由/RAG/记忆/5000步状态游走通过 |
| 既有明文loopback网络 | 虚拟设备、原生Body、Owner HTTP/CLI与重启回归通过 |
| 新TLS网络 | 真实HTTPS/WSS、PCM/播放ACK、Owner CLI、证书拒绝和重启恢复通过 |
| 最终TLS协商 | **TLSv1.3 / TLS_AES_256_GCM_SHA384** |
| 输入一致性 | 运行前后源码、协议JSON、夹具、配置和锁文件指纹一致 |

输入SHA-256：`d77bc889ef2af5831b5798731b2661d21e91bcca6db0d0cb00940aa9800ffc66`。5条SWIG DeprecationWarning继续原样保留于pytest.log，没有隐藏。原有评测采用Mock与本机哈希/摘录夹具，不代表真实模型效果。

版本0.7.2已通过本机离线locked同步。没有新增依赖或升级现有依赖包；因使用ssl_context_factory，将Uvicorn最低声明从0.34提高到原已锁定/安装的0.54。Python的OpenSSL实测版本为3.6.1。

## 新增能力与证据

- 默认仍为127.0.0.1的HTTP/WS；显式TLS时加载PEM证书/私钥，非loopback绑定必须有TLS。
- 服务端最低TLS1.2；证书/私钥不匹配、无效文件、加密密钥缺失/错误密码均失败，不弹密码提示、不回退明文。
- Owner CLI增加--https/--tls-ca，保留固定127.0.0.1、禁止代理/重定向及独立Owner权限；证书链与主机名始终验证。
- CLI关闭代理头解析；本机票据、虚拟设备WS、文件上传和Owner入口同时检查真实loopback来源及原Host/Origin规则。

新增25项测试覆盖正常/不完整TLS配置、非loopback明文拒绝、绑定IP与端口、实际传入Uvicorn的SSLContext、加密私钥与密码不回显、错误密钥配对、无效CA、Owner HTTPS验证策略、SSLKEYLOGFILE不启用会话日志，以及远程ASGI来源伪造localhost Host/转发头不能取得模拟器或上传权限。

TLS网络夹具在临时目录用已有openssl生成两套独立CA和叶证书：

1. 客户端显式信任正确CA后，HTTPS健康检查、Owner记忆确认、虚拟设备WSS与原生Body WSS成功。
2. 错误CA与不在SAN中的主机名均触发证书验证失败；向TLS端口发送明文HTTP得不到明文响应。
3. 已建立可信TLS的连接仍须提供正确设备密钥；错误密钥得到403。
4. 原生Body通过WSS收到有界PCM并返回播放ACK；Owner CLI真实子进程在显式CA下成功，默认信任拒绝临时测试CA。
5. Owner请求的伪造转发头不改变本机真实来源；服务重启后新session重新握手，确认记忆仍可查询。

整个过程保持Mock，不接收真人音频或触发实体执行。证书私钥、临时数据与服务进程在结束时清理；运行目录只保留结果和服务日志，没有安装CA到系统。

## 未验证项

- 非loopback实际部署、正式证书签发/续期和网络访问范围。
- Body固件的TLS证书验证、凭据存储、网络切换与物理安全。
- 在线Opus与原版小智固件互操作。
- 真实模型、声学、此次浏览器GUI和实体硬件测试。
- 双方版本确认及协议冻结。

[Body待确认清单](../protocol/body-readiness.json)只新增tls_server_implemented/local_wss_verified=true，wss_deployment_tested、hardware_tested、joint_confirmation和protocol_frozen继续为false。使用方式见 [TLS配置](tls.md)。
