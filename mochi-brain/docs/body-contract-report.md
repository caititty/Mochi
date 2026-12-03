# 0.7.4 Body交接契约修订报告

日期：2026-11-30，Asia/Shanghai。接收Body的0.7.2只读核对与交接提案后，完成Brain侧契约修正、独立验证例子和逐项回复。只修改Brain，未导入或运行Body环境，未启动设备可达部署或实体执行。

## 已修复的差异

BodyHello使用专用BodyCapabilities，直接在字段类型中要求显式cancel_ack=true、仅wag_tail/blink_request动作能力和max_action_ms≤2000。原有运行时拒绝的假值/缺失值/nod/rest/超限现在也被独立JSON Schema拒绝。

共享能力的uniqueItems、非空表情需neutral、音频能力需mochi-pcm-v1等跨字段规则也导出。action范围的DownCancel缺失/空command_id在Schema中被拒绝，与原运行时一致。通用模拟器动作仍保留nod/rest，不扩展Body物理能力。

没有增加拒绝原因字段或新action_result枚举，没有改变Body遥测结构，也没有把schema验证等同于身份、动态会话或硬件验证。

## 对外交付

- [对Body逐项回复](BODY_HANDOFF.md)：补充地址/凭据/证书状态、启用方法、物理映射责任、拒绝原因处理、预算与双方待办。
- [草案修订清单](../protocol/body-contract-manifest.json)：27份核心实现/Schema/配置/测试文件的SHA-256。
- [便携样例](../evaluation/fixtures/body-contract-vectors.json)：46个JSON正反例、6个PCM hex帧、7个有状态场景；无凭据。
- [校验脚本](../evaluation/body_contract.py)：独立JSON Schema与Pydantic静态解析校验、PCM解析和manifest检查。7个会话场景另由pytest执行。
- [真实文字联动配置示例](../config/body-linked-llm.example.yaml)：设备入口可显式启用，动作关闭、模拟标记、语音未配置；不包含密钥。

本次修订ID：`sha256:86d08268b4e92f5f4b3c46a0d3952f04d5a244cf701dc794f0cf31807ec33ba7`。

这是内容寻址的Brain草案快照，不是双方签署或冻结版本。未来修改受控文件需重新导出并交付新manifest；完整评测只检查，不自动重写。

## 最终完整评测

命令：`.venv/bin/mochi evaluate --suite full`，退出码0。

运行ID：`20261130-094218-fd5ce5fd`。

[自动报告](../evaluation/runs/20261130-094218-fd5ce5fd/report.md) · [JSON与完整输入指纹](../evaluation/runs/20261130-094218-fd5ce5fd/report.json) · [JUnit](../evaluation/runs/20261130-094218-fd5ce5fd/junit.xml) · [契约检查](../evaluation/runs/20261130-094218-fd5ce5fd/body-contract/body-contract.json)

| 检查 | 实际结果 |
|---|---|
| Python | **486 passed，0 failed/error/skipped，5 warnings**；pytest9.56秒 |
| 本轮新增 | 52个静态JSON/PCM样例测试、1项manifest测试、7个会话场景；合计60项 |
| 静态契约 | 46个JSON分别符合预期的Schema/Pydantic解析结果，6个PCM帧符合预期 |
| 有状态场景 | epoch变化、uptime回退、模式变化、旧session、未知动作、错误/正确取消ACK及取消超时均通过 |
| 前端 | TypeScript/Vite生产构建、Node2项测试通过 |
| Ruff | check、format --check通过，121个Python文件 |
| 既有网络 | 虚拟设备、原生Body合成客户端、Owner HTTP/CLI、HTTPS/WSS及重启回归通过 |
| 修订一致性 | manifest与27份源文件一致，运行前后完整输入指纹一致 |

完整输入SHA-256：`7ce0ddc5c320184d9a2560a9d99ebdbc883b85e26dae7e8b56eb5495a4e293f4`。原有5条SWIG DeprecationWarning保留在日志，未隐藏。

本轮回归强制Mock/MockTransport，未调用用户真实LLM服务。项目更新至0.7.4并完成离线locked同步，无新增依赖。当前已经运行的本机文字聊天服务没有被切换成Body部署。

## Body只读对照

执行evaluation/body_audit.py，输出见[evaluation/body-contract-readonly-audit.json](../evaluation/body-contract-readonly-audit.json)。核对时五份Body管理协议Schema/示例/GATT参考文件与Body原件一致，状态与命令示例有效；不表示Body WSS/驱动/取消实现或双方互通已完成。

## 接口边界与待办

静态运行时校验指Pydantic消息解析，不包含鉴权、当前session/turn/command绑定、时间窗和队列状态；这些仍需会话层判断。未声明Schema和运行时对所有JSON数字词法、类型及边界完全等价，本轮覆盖的是所列条件与样例。

正式WSS地址、证书/CA和独立设备凭据仍待部署配置；不能将127.0.0.1交给ESP32作为Mac地址。Brain提供可复现的本机TLS路径与配置示例，本轮未开启远程监听，也未创建或发送真实设备凭据。

Body仍需实现可信传输、真实能力广告、队列取消及ACK，并用自己的实现独立核对新指纹/样例。LocalLimits.reviewed=false与B2电源未冻结仍由Body独立维护，本轮不解除任何限制。双方确认、协议冻结、Opus互通、目标驱动、实体与供电/温升试验继续未完成。
