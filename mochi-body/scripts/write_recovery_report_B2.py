#!/usr/bin/env python3
"""Generate RC1 review and evidence manifest from real native/model records."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/recovery_B2'


def main():
    r=json.loads((OUT/'checks.json').read_text());n=json.loads((OUT/'native_verification.json').read_text())
    target=ROOT/'output/electronics/recovery_B2'
    assert r['status']=='PASS'
    assert n['network_sha256']==hashlib.sha256((ROOT/'electronics/recovery_B2.json').read_bytes()).hexdigest()
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    env=os.environ.copy();env['NODE_PATH']=str(runtime/'node_modules')
    subprocess.run([str(runtime/'bin/node'),str(ROOT/'scripts/render_kicad_previews_B22.cjs'),str(target)],cwd=ROOT,env=env,check=True,capture_output=True,text=True,timeout=180)
    report=ROOT/'reports/B2_recovery_review.md'
    lines=['# B2恢复供电与架构收敛 · RC1 · 2026-11-29','',
      '**完成了独立供电候选、IP1双重启动阻断诊断和恢复请求契约。没有完成可用的恢复充电电路，也没有把79IC缩减为已验证产品。IP1仍是当前主电源，RC1尚未接入。**','',
      '## 可复核的启动阻断','',
      '1. IP1的控制电源直接来自VBAT_PROT。PCM切断、端口失电时，CM/CS/IP逻辑和远端温控域失电，不能生成第一路输入许可。理想模型明确给出未定义输出，没有把失电逻辑伪装成可靠低电平；当前DNP与下拉只限定候选默认状态。',
      '2. 即使单独补足控制供电，IP1的IP_HARD_GUARD仍包含UV_RUN_OK_N。用实际门图固定该节点为假、其余观察及请求均为真，三路充电使能依然全为假。因此仅加USB电源不能修复恢复充电。',
      '3. 不可把VBAT_PROT全局重命名为新控制电源。BQ的BAT端、电池连接器与欠压分压必须测真实保护后端口，逻辑VCC/上拉/环路激励则需逐项迁移，远端回流、NTC和未供电接口另行分析。',
      f'已经导出[电池域引脚清单](recovery_B2/IP1_battery_domain_pin_inventory.csv)：{r["battery_domain_pin_count"]}处；它是迁移审核清单，未擅自改线。直接并接在VBAT_PROT/GND的原图电容标称和为{r["IP1_direct_battery_capacitance_sum_F"]*1e6:.1f}µF，不是整个未来控制域有效电容或启动负载。','',
      '## 独立控制供电候选','',
      'RC1使用[TPS2116官方规格书](https://www.ti.com/lit/ds/symlink/tps2116.pdf)的优先模式：VIN1与MODE接外部VUSB_3V3，VIN2接VBAT_PROT；两个VOUT引脚相连，ST仅作来源状态，不作为电压正常或充电授权。PR1采用180k/100k、1%候选；两个输入各1µF，输出10µF候选，准确无源MPN、布局和有效电容未定。输出隔离连接RRC4保持DNP。',
      '',f'厂家PR1参考与漏电上限叠加电阻容差的{r["threshold_corners"]}组端点计算，切换门限为{r["PR1_trip_min_V"]:.3f}–{r["PR1_trip_max_V"]:.3f}V。该区间覆盖2.79V参考复位点两侧，不能声称切换前始终不复位。必须允许控制域掉电并重新要求本地边沿。',
      '',f'{r["supply_cases"]}组静态输入/门限组合已输出，USB=3.15/3.3/3.45V且电池端口0V时，理想选择表可为MUX供电。3.15/3.45V仅为本轮压力输入，不是对TLV704输出精度的重新定义。输出DNP隔离，未为IP1供电。',
      '',f'切换压降采用I·Δt/C敏感性：{r["gap_cases"]}组中{r["gap_brownout_pressure_cases"]}组跌破2.79V参考点。6.2µs仅是3.3V特定条件下的厂家典型切换时间，100/1000µs是压力假设，均不是真实最坏时间。启动采用C·ΔV/tSS加恒定负载；{r["inrush_cases"]}组中{r["inrush_over_150mA_pressure_cases"]}组超过现有TLV704的150mA额定输出，保留为待处理反例，不能认定现有USB LDO足够。',
      '', 'TPS2116的反向阻断只覆盖其自身功率通路；没有证明信号引脚、NTC线或外部保护器件不会回灌。VUSB_3V3上游仍需核对现有TLV704的反向电流、启动、过压/热及默认USB取电预算；不能把辅助电源放在依赖自身许可的CHG_IN后面。','',
      f'原生KiCad {n["version"]}：单页、{n["instances"]}实例（包含1个逻辑接口，非连接器选型）、1个IC、{n["named_nets"]}网络；逐引脚网表相符，ERC {n["erc_errors"]}错误/{n["erc_warnings"]}警告，无豁免/忽略规则。片内同一VOUT的7脚采用passive类型并在图中与2脚相连，以避免把内部同一输出误报为两路电源争用；编号/连接均未删除。','',
      '## 恢复请求契约与电池未知项','',
      '新增Python模型只输出RECOVERY_REQUEST，hardware_CE始终为未知/未实现，运行请求始终为假。它要求控制电源、USB资格、包/机芯热状态、包内NTC、硬件健康与准确电池的恢复许可全部成立，并且观察到本地OFF后新的ON边沿。远程请求不产生该边沿，也不覆盖任何许可。',
      '', '故障、供电撤销或60s请求截止会停止请求；60s仅为测试契约假设，不是电池可承受时间。持续供电时的故障锁存恢复要求观察USB消失及本地OFF，再经过新的本地ON。掉电会丢失模型故障历史，但同时遗忘OFF观察，重新上电且开关一直ON不启动；跨掉电的故障持久化尚未实现。完成恢复也不自动转入整机运行。物理电路尚未实现这份契约；其“USB在场允许本地OFF→ON启动恢复”的行为是提案，未改写IP1原来的低压静置恢复策略。',
      '',f'{r["request_cutset_cases"]}组布尔请求条件和{len(r["transition_scenarios"])}项转换场景满足所列模型性质。pack_evidence=True只存在于假设测试夹具，项目中的pack_recovery_evidence_complete仍为false。当前资料不允许实际发出恢复充电授权。',
      '', '[BQ25895资料](https://www.ti.com/lit/ds/symlink/bq25895.pdf)描述了低电压充电与SYS供电行为，但这不等同于LP954896准确PCM切断后允许充电。必须确认组包恢复路径、禁止零伏充电条件、最大恢复电流/时间、NTC接参考地与损坏/缺失包识别；不能短接PCM、伪造NTC或用固定电阻将TS改为正常。当前未从未知端口电压推断真实电芯电压。',
      '', '## 79IC收敛的候选结论','',
      '| 方案 | 资料支持的能力 | 本项目仍缺的功能/证据 | 当前结论 |',
      '|---|---|---|---|',
      '| IP1分立参考 | 已有真实门/触发器/延时连接，可追踪旧反例 | 79IC及无源布局、功耗、成本、公共故障、恢复供电 | 保留验证基线，不冻结为产品 |',
      '| LTC2937 | 六路监测/时序、EEPROM自主启动、可配置故障响应 | 外部温控/CC/输入保护仍要保留；本地确认及I2C不可重启约束须外部保障；准确SKU/配置/封装与启动行为需验证 | 优先做时序块替代评估，不声称单芯片替代79IC |',
      '| TPS38700 | 多路时序和I2C配置；具体器件选项影响启动/输出功能 | 不能假设内置电压监测；须配合监测器、准确OTP选项和掉电配置；对个人小批量可获得性未确认 | 备选，暂不生成未经验证的整机替换网表 |',
      '', '[LTC2937 Rev B](https://www.analog.com/media/en/technical-documentation/data-sheets/LTC2937.pdf)有一个关键接法约束：低压供电必须按资料将VDD与VPWR同时接2.9–5.5V外源，不能把“2.9V输入”直接套到VPWR单独接法。候选故障字段应考虑响应外部FAULTB、禁止freeze、禁止自动重试；仅写这些意图并未验证寄存器镜像或I2C/ON恢复通道。',
      '', '[TPS38700 Rev B](https://www.ti.com/lit/ds/symlink/tps38700.pdf)的应用包含外部电压监测器。精确订货选项、OTP功能和启动状态必须匹配后才可布线。两种候选都未录入虚构单件价格、总成本、节省面积或最终IC数量，也未安装厂家配置软件。',
      '', '下一轮具体设计输入：先计算整个迁移控制域的最坏静态/启动电流并选择辅助源；在保留真实电池测量的前提下迁移控制供电；将运行欠压与有厂家许可的恢复资格分别实现；再按相同反例评估紧凑时序替代。当前不扩大毛绒尺寸、不采购、不修改Brain。','',
      '## 文件与复现','',
      '- [供电原理图预览](../output/B2_RECOVERY_REVIEW.html) · [可编辑KiCad](../electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro)',
      '- [参数](../config/recovery_B2.json) · [声明网络](../electronics/recovery_B2.json) · [官方归档清单](../research/recovery_B2/download_manifest.json)',
      '- [检查与反例](recovery_B2/checks.json) · [PR1扫描](recovery_B2/PR1_corners.csv) · [静态选择表](recovery_B2/supply_corners.csv)',
      '- [切换压降](recovery_B2/gap_sensitivity.csv) · [启动压力](recovery_B2/inrush_sensitivity.csv) · [请求条件](recovery_B2/request_cutset.csv)',
      '', '```sh','.venv/bin/python scripts/build_recovery_B2.py','.venv/bin/python scripts/check_recovery_B2.py',
      '.venv/bin/python scripts/write_recovery_report_B2.py','```','',
      '**B2四项验收仍为1项满足、3项开放。** 当前结果不是SPICE/实测，不是恢复充电安全批准；电池/充电专业评审与整机温升实测继续保留在B7。','']
    report.write_text('\n'.join(lines))
    figures=''.join(f'<figure><a href="electronics/recovery_B2/{html.escape(p.with_suffix(".svg").name)}"><img src="electronics/recovery_B2/{html.escape(p.name)}" alt="RC1 native KiCad schematic"></a></figure>' for p in sorted(target.glob('*.png')))
    page=ROOT/'output/B2_RECOVERY_REVIEW.html'
    page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body RC1恢复供电评估</title><style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#293c42;margin:32px auto;max-width:1250px;padding:20px}.notice{background:#ffe7bb;padding:20px;border-radius:12px}img{width:100%;background:white}figure{margin:20px 0}a{color:#12646a}</style><h1>RC1 · 独立恢复供电评估</h1><p class="notice"><b>输出RRC4保持DNP；未接入IP1，未实现恢复充电。</b> 1IC/9实例的供电候选不等于已把79IC整机缩减为1IC。恢复资格的准确电池证据仍缺失，不能用于实物接线。</p><p>已复核双重启动阻断、1008组静态供电组合、256组请求条件及13项转换场景；保留7组掉压和4组启动电流压力反例。理想/敏感性计算，不是SPICE、热或实测结果。</p><p><a href="../reports/B2_recovery_review.md">完整报告与限制</a> · <a href="../electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro">可编辑工程</a> · <a href="B2_POWER_INTEGRATION_REVIEW.html">当前IP1主电源</a> · <a href="B2_REVIEW.html">B2验收</a></p>'''+figures+'</html>')
    files=[ROOT/p for p in ['config/recovery_B2.json','electronics/recovery_B2.json','electronics/power_integration_B2.json',
        'scripts/build_recovery_B2.py','scripts/check_recovery_B2.py','scripts/recovery_model_B2.py','scripts/write_recovery_report_B2.py',
        'research/recovery_B2/bom_overrides.json','research/recovery_B2/download_manifest.json',
        'scripts/kicad_network_review.py','scripts/build_kicad_power_B22.py','scripts/power_integration_model_B2.py']]
    files += [report,page]
    for folder in [OUT,target,ROOT/'electronics/kicad_recovery_B2',ROOT/'research/recovery_B2/sources']:
        files += [p for p in folder.iterdir() if p.is_file() and p.name!='evidence_manifest.json']
    manifest=dict(scope='RC1 standalone supply and request-only assessment; does not approve recovery charging',
        files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))])
    (OUT/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(report=str(report.relative_to(ROOT)),evidence_files=len(manifest['files']),safety_approval=False)))


if __name__=='__main__':main()
