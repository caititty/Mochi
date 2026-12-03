# HTTPS/WSS 配置与本机验证

版本0.7.2。Brain增加可选的TLS监听和校验证书的本机管理客户端。默认启动方式仍为 `127.0.0.1:8000` 的HTTP/WS；Body、Owner与动作开关保持默认关闭。

已完成临时CA签发证书的真实loopback HTTPS/WSS验证。**尚未部署远程服务，未接入实体Body，协议未冻结。** 本机TLS通过不代表设备证书存储、实际网络切换或ESP32固件兼容已经验证。

## 服务端

准备适用于客户端访问地址的PEM证书链和匹配私钥。使用已有证书显式启动：

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
.venv/bin/mochi serve --config config/default.yaml --port 8443 \
  --tls-cert /absolute/path/server-chain.pem \
  --tls-key /absolute/path/server.key
```

这仍只监听127.0.0.1；访问地址改为 `https://127.0.0.1:8443/`，设备WebSocket改为 `wss://127.0.0.1:8443/ws/body`。证书SAN必须覆盖客户端实际使用的IP或主机名。浏览器也必须信任签发链；本项目不自动更改系统或浏览器信任库。

私钥加密时，密码只从启动环境的 `MOCHI_TLS_KEY_PASSWORD` 读取，不接受命令参数或YAML正文。缺密码、错密码、无效证书或不匹配密钥会在监听之前失败，不弹交互式密码提示、不退回明文。更新证书后需重启服务；没有自动签发、续期或热加载。

服务上下文显式要求TLS1.2或更高，使用HTTP/1.1和原有WebSocket；没有引入HTTP/2或反向代理。Python的证书链加载只检查材料能否用于服务，客户端仍须验证证书链、有效期和访问地址。[Python ssl 文档](https://docs.python.org/3.12/library/ssl.html)说明了服务端加载与客户端验证的区别。

`--host`允许显式IP地址或localhost；非loopback绑定必须同时提供有效TLS证书/私钥。该选项用于后续局域网部署准备，本轮所有监听与测试都使用127.0.0.1。未创建公网映射、未改防火墙或路由器。实际局域网部署还需确认地址、证书、设备信任和访问范围。

TLS上下文通过[Uvicorn 0.54的SSL上下文工厂](https://raw.githubusercontent.com/Kludex/uvicorn/0.54.0/uvicorn/config.py)传入，避免二次加载加密私钥产生交互提示。本机原来已锁定/安装0.54.0；项目最低约束提升到0.54，依赖包版本未升级，未新增依赖。Uvicorn的监听与HTTPS配置参见[官方配置文档](https://uvicorn.dev/settings/)。

## 本机接口与设备接口

所有CLI服务明确禁用代理头解析，X-Forwarded-For / X-Forwarded-Proto不能改变应用看到的连接来源或TLS状态。不提供可从网络请求开启的“信任代理”开关。未来使用反向代理需要单独审查真实来源与TLS边界。

模拟器票据、虚拟设备WebSocket、模拟器文件上传和Owner管理均要求真实loopback来源；原有Host/Origin规则也保留。因此，即使将来显式绑定其他网卡，远程客户端仅伪造localhost Host或转发头，也不能获得本机调试/管理权限。

远程设备的入口仍是 `/ws/body`，要求实际WSS、独立设备Bearer凭据及原有hello能力校验；TLS不能代替设备鉴权或Body本地安全门。Origin和query继续被拒绝，`hardware_verified`仍为false。当前TLS为服务端证书认证加应用层设备密钥，没有声称提供mTLS或硬件远程证明。

## 所有者CLI

服务为HTTPS时，使用独立Owner凭据和显式CA：

```bash
.venv/bin/mochi owner --device-id body:mochi-001 --port 8443 \
  --tls-ca /absolute/path/ca.pem --request list-memory.json
```

`--tls-ca`启用HTTPS并只加载该信任文件。若信任链已经在本机默认CA中，可改用 `--https`。命令仍只连接127.0.0.1，证书也需覆盖该IP；IPv6专用监听无法由这个固定IPv4管理客户端访问。

客户端强制验证证书链和主机名，没有 `--insecure`；不使用环境代理、不跟随重定向，也不会因校验失败自动降级到HTTP。文件导入的 `--file`、版本参数和资料外发限制与原Owner命令一致。普通HTTP服务继续使用不带这两个选项的原命令。

服务端和新建客户端SSLContext都不会因为环境 `SSLKEYLOGFILE` 而启用会话密钥日志。证书私钥应存放在版本控制之外；仓库的certs目录与.key文件已排除，本轮没有保存可复用的测试私钥。

## 可复现联测

复用本机已存在的openssl；不安装新软件：

```bash
.venv/bin/python evaluation/wss_network.py --output-dir /tmp/mochi-wss-check
# 连同原有HTTP/WS平台和所有单测：
.venv/bin/mochi evaluate --suite full
```

夹具在临时目录生成两套互不信任的CA/叶证书，运行真实TLS服务并在结束时清理私钥、临时数据库和进程。只在显式客户端上下文中加载CA，不修改系统信任。报告写入指定目录；没有真实个人数据、模型请求或电机执行。

覆盖：可信证书的HTTPS/WSS与音频ACK、错误CA拒绝、错误主机名拒绝、明文HTTP拒绝、WSS仍要求设备密钥、代理头不影响本机Owner来源、实际CLI在显式CA下成功而默认信任拒绝测试CA、服务重启后的新session与数据恢复。单测还覆盖加密私钥、证书/密钥不匹配、绑定与端口校验，以及远程伪造本机Host无法获取模拟器权限。

这些结果只作为Brain软件证据。远程WSS部署、正式证书生命周期、Body端证书验证/密钥保存、在线Opus、真实音频与硬件测试，以及双方协议确认仍需后续完成，见[待确认项](../protocol/body-readiness.json)。
