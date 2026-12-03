#!/usr/bin/env python3
"""Publish verified Body-only host evidence without claiming Brain integration."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    folder=ROOT/'reports/native_host';tests=json.loads((folder/'with_tls.json').read_text())
    assert tests['status']=='PASS' and tests['loopback_TLS_mock_peer_tested']
    assert not tests['Brain_service_contacted'] and tests['physical_actions']==0
    for row in tests['source_fingerprints']:
        assert hashlib.sha256((ROOT/row['file']).read_bytes()).hexdigest()==row['sha256'],row['file']
    snapshot=json.loads((ROOT/'protocol/brain_073_reference/manifest.json').read_text())
    peer=json.loads((folder/'peer_revision_check.json').read_text())
    policy=sum('.test_native_host.' in t for t in tests['test_ids']);network=sum('.test_native_wss.' in t for t in tests['test_ids'])
    assert policy+network==tests['tests_run']
    report=ROOT/'reports/B5_native_host_review.md'
    report.write_text(f'''# B5宿主机原生Body联动参考 · 2026-11-30

**body-host/0.1.0已完成Body自己的软件参考和对照测试；尚未连接Brain实际服务、未构建ESP-IDF、未实现真实音频/动作。协议未冻结，B5与BODY-014仍开放。**

本轮收到用户转发的Brain 0.7.3交接。实现期间Brain目录已观察到{peer['brain_version']}，四份协议与本地候选快照一致；其中hello/downlink与用户原交接指纹不同，差异保存在清单中，需要Brain重新确认。未编辑Brain目录或改变其运行服务。

实现包括验证证书的WSS客户端、独立设备身份头、hello/context绑定、服务端时间基准与本地单调时钟、有限文字/neutral软件队列、先停后取消ACK、迟到帧与旧会话隔离、严格JSON及默认动作拒绝。capabilities.actions为空，音频关闭；传感值继续null，宿主机网络不伪装为ESP32 Wi-Fi。

Body独立测试为{policy}项策略/队列和{network}项真实loopback TLS/WS，共{tests['tests_run']}项通过。TLS对端是Body自己创建的合成服务，不是Brain；证书与私钥只在临时目录创建并清理，不改系统信任。原有43项C++策略及15项Body管理协议检查另有报告，不把Brain的Python/前端测试计入Body。

测试覆盖取消停止完成后才ACK、停止失败不ACK、turn/action作用域、迟到文本/动作、断线清理、新nonce/epoch/session、默认动作拒绝、JSON错误/重放、队列上限、证书链/主机名/密钥失败、重定向及明文禁止和文字speak=false。合成音频缓冲只验证作用域，不代表PCM播放器或真实TTS。

本轮没有接入ASR/TTS、在线Opus、Wi-Fi/BLE真实驱动、C++目标动作门控或电机。seq/deadline记录是宿主机适配提案，不是已完成目标可信链。Brain附加遥测门槛和simulated标记不能覆盖本地保护；电源B2及CB1未闭合项不因本轮测试改变。

接口复用已存在的aiohttp {tests['dependencies']['aiohttp']}与jsonschema {tests['dependencies']['jsonschema']}，未安装软件。TLS/自定义头与信任配置依据[aiohttp客户端文档](https://docs.aiohttp.org/en/stable/client_reference.html)及[SSL配置](https://docs.aiohttp.org/en/stable/client_advanced.html#ssl-control-for-tcp-sockets)，没有另写WebSocket握手实现。

下一步由Brain交付启用后的可达WSS地址、CA/证书说明、设备ID和独立设备凭据；Body只按明确配置进行无电机联合测试。本轮没有实际使用这些连接参数，也没有调用真实LLM。

- [给Brain的完整回传](../docs/BODY_TO_BRAIN_REPLY_073.md)
- [测试JSON](native_host/with_tls.json) · [日志](native_host/with_tls.log) · [当前修订核对](native_host/peer_revision_check.json)
- [Body hello样例](../protocol/body/host-hello.example.json) · [协议快照指纹](../protocol/brain_073_reference/manifest.json)
- [状态管理Schema](../protocol/body/status.schema.json) · [本地ControlGate](../firmware/body/include/control_gate.hpp)

```sh
.venv/bin/python scripts/test_body_native.py
.venv/bin/python scripts/test_body_native.py --network
.venv/bin/python scripts/write_native_host_report.py
```

第二条仅需本机临时端口，不连接Brain；运行实际客户端须另行收到确认的部署参数。所有结果不是实体安全或双方互操作验收。
''')
    paths=[report,ROOT/'scripts/write_native_host_report.py',ROOT/'scripts/check_brain_handoff.py',
        ROOT/'requirements-body-host.txt',ROOT/'docs/BODY_TO_BRAIN_REPLY_073.md',ROOT/'docs/body_brain_bridge.md',
        ROOT/'protocol/body/host-hello.example.json',ROOT/'protocol/body/status.example.json',ROOT/'reports/brain_handoff_check.json']
    paths += [ROOT/r['file'] for r in tests['source_fingerprints']]
    paths += [p for p in folder.iterdir() if p.is_file() and p.name!='evidence_manifest.json']
    keys=list((ROOT/'tmp/body-host').rglob('*.key'))
    assert not keys,'Fixture private keys still present; do not publish cleanup claim'
    manifest=dict(status='EVIDENCE_CONSISTENT_NOT_JOINT_ACCEPTANCE',date='2026-11-30',tests=tests['tests_run'],
        Brain_service_contacted=False,physical_actions=0,temporary_fixture_private_keys_remaining=0,
        files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(paths))])
    (folder/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(report=str(report.relative_to(ROOT)),policy_tests=policy,TLS_mock_tests=network,Brain_service_contacted=False)))


if __name__=='__main__':main()
