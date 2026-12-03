# 评测证据与复跑

从项目根目录运行 `.venv/bin/mochi evaluate --suite full`。只运行固定合成集则使用 `--suite local`。

每次结果在 `evaluation/runs/<run-id>/`：report.md/json、逐题 local.json、JUnit、Python/Node/构建日志和真实网络/重启日志。退出码 0 只表示所选范围通过；local 通过不代表网络、全量测试或真实模型验收。

固定数据为 `fixtures/phase6.json`；初始基线为 `phase6-baseline.json`。最终第六阶段记录见 [验收报告](../docs/phase6-report.md)，命令与指标定义见 [评测说明](../docs/phase6.md)。已有 Phase 1–5 文件保留为历史证据，不因新版本而改写原阶段报告。

评测始终强制 Mock；真实 API、声学、浏览器文件选择及 Body 的 not_run 项单独列明。临时网络服务只监听 loopback，并使用临时档案。监听权限受限时应记录网络失败，不能写成通过。每次只清理该次创建的服务进程。

0.7.1完整评测新增owner_network：本机所有者HTTP、实际CLI子进程、合成Body查询/撤销以及数据库重启恢复。基础评测进程强制MOCHI_OWNER_ENABLED=false；该专用夹具才显式启用并生成临时独立密钥，未使用真实个人数据或硬件。

0.7.2完整评测增加wss_network，使用已有openssl在临时目录创建CA/叶证书，验证HTTPS、WSS、证书/主机名拒绝、明文拒绝、Owner CLI及重启；结束时清理临时PKI与数据库，不修改系统信任。远程部署与实机验证仍标为未运行。

0.7.4增加body_contract检查，独立对照46个JSON的Schema/运行时解析与6个PCM帧，并检查当前草案manifest。7个会话场景由pytest执行，静态校验命令不冒充执行了状态机测试。更新协议源文件后需显式重新导出Schema和草案manifest；完整评测不会自动覆盖它们。

0.8.0 增加 independent_services：真实 loopback HTTP 传输、合成语音模型，逐项验证 ASR/TTS 的独立配置。`wheel_check.py` 另在临时环境离线安装 wheel，检查打包网页、源码目录外聊天与隔离文档解析；不调用真实服务。当前发布随附证据位于 `releases/0.8.0/`。
