#!/usr/bin/env python3
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
geo=json.loads((ROOT/'reports/wireless_geometry.json').read_text());s=next(c for c in geo['candidates'] if c['placement']==geo['selected_for_evaluation'])
bom=json.loads((ROOT/'research/bom.json').read_text());sources=json.loads((ROOT/'research/sources.json').read_text())
links=[('Body 阶段看板 / 当前缺口','../reports/phase_status.md'),('各阶段目标与验收','../docs/ROADMAP.md'),
       ('B2.4 充电契约与CE候选（当前）','../reports/B24_charge_review.md'),
       ('B2.1 选型及电源审查','../reports/B2_selection_review.md'),('B2电源架构','../electronics/power_architecture_B2.md'),
       ('Body 职责 / Brain 边界','../docs/PROJECT_SCOPE.md'),('Body 项目入口','../README.md'),
       ('4G 扩展可行性报告','../reports/4g_feasibility.md'),('BLE GATT 接口文档','../docs/BLE_interface.md'),
       ('统一 BOM / 采购与资料入口','../research/BOM.md'),('标准版装配 STEP','cad/wireless/mochi_wifi_ble_P02.step'),
       ('4G 虚拟评估装配 STEP','cad/wireless/mochi_4g_expansion_eval_P02.step'),('4G 净空/路线 STEP','cad/wireless/mochi_4g_clearance_review_P02.step'),
       ('参数与来源标记','../config/wireless.json'),('参数化 CAD 脚本','../cad/build_wireless.py'),
       ('电路架构与电平/电源方案','../electronics/wireless_power_plan.md'),('NetworkManager / 固件架构','../docs/wireless_architecture.md'),
       ('电流 / 续航 / 热敏感性','../reports/wireless_power_thermal.md'),('仿真任务及 Mock 边界','../docs/wireless_simulation_plan.md'),
       ('与现有 Brain 的版本映射','../docs/body_brain_bridge.md'),('固件策略核心 / 测试入口','../firmware/body/README.md'),
       ('几何原始检查记录','../reports/wireless_geometry.json'),('STEP/STL 导出检查','../reports/wireless_export_verification.json')]
items=''.join(f'<a href="{u}">{t}<span>↗</span></a>' for t,u in links)
table=''.join(f'<tr><td>{c["placement"]}</td><td>{len(c["collision_pairs"])}</td><td>{len(c["outside_inner_cavity"])}</td><td>{len(c["extraction_blockers_after_listed_removals"])}</td></tr>' for c in geo['candidates'])
html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body · 无线扩展评审</title>
<style>*{box-sizing:border-box}body{margin:0;background:#f7f5ef;color:#293e35;font:15px/1.75 system-ui,-apple-system,sans-serif}main{max-width:1180px;margin:auto;padding:38px 28px}h1{font-size:37px;line-height:1.3;margin:10px 0}h2{font-size:24px;margin-top:36px}.eyebrow{letter-spacing:.13em;font-size:12px;color:#79657d;font-weight:700}.muted{color:#667366}.note{background:#f1e3d5;padding:18px 22px;border-left:4px solid #ad7953;border-radius:7px;margin-top:20px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:24px 0}.stats div{background:#e6ece3;border-radius:12px;padding:16px}.stats b{display:block;font-size:27px}img{width:100%;display:block;border-radius:12px}.compare{background:#faf8f3;border:1px solid #dfdfd3;border-radius:14px}.links{display:grid;grid-template-columns:1fr 1fr;gap:9px}.links a{display:flex;justify-content:space-between;text-decoration:none;color:inherit;background:white;border:1px solid #dfdfd5;border-radius:8px;padding:13px 17px}table{width:100%;border-collapse:collapse;background:white}td,th{padding:11px 15px;border-bottom:1px solid #e4e4db;text-align:left}th{background:#e6ece3}.refs{display:grid;grid-template-columns:1fr 1fr;gap:15px}.small{font-size:12px;color:#6d776c}@media(max-width:700px){main{padding:24px 16px}.stats,.links,.refs{grid-template-columns:1fr}h1{font-size:29px}}</style>
<main><div class="eyebrow">MOCHI BODY / P0.2 / WIRELESS EXPANSION REVIEW</div><h1>标准版先行，4G 保留工程候选。</h1><p class="muted">设计基线 2026-11-27 / 项目整理 2026-11-28 · 内置 Wi-Fi / BLE · 原外观尺寸保持 · 未购买硬件</p>
<p><strong>当前主阶段 B2：标准版选型与电源方案冻结。</strong> B2.4已交付充电时序契约、降级故障锁存和独立CE候选；256组故障输入组合通过宿主机检查，ERC0错4警告。实际源/电压检测、关机控制和独立硬件锁存未实现。本页整机几何为P0.2旧选型。<a href="../reports/B24_charge_review.md">查看本轮审查</a> / <a href="../reports/phase_status.md">阶段看板</a></p>
<div class="note"><strong>4G 整机暂不放行。</strong>前部载板与右前天线/路线预算已进行几何复核，但实际载板、天线、组包、固定承力、弱信号功耗和热边界尚未闭合。原P0.1机芯深度107.5mm超过90mm目标的问题仍保留。没有将零交叠写成安全或生产通过。</div>
<div class="stats"><div><b>BOMCOUNT</b>BOM条目 / SOURCECOUNT项来源</div><div><b>2</b>标准 / 4G评估装配</div><div><b>3</b>载板位置比较</div><div><b>108</b>条件热敏感性工况</div></div>
<h2>保持原始外观基准</h2><div class="refs"><img src="../references/01_Original_Multiangle.png" alt="原始外观基准"><img src="../references/02_Original_Six_Views_and_Expressions.png" alt="原始六视图和表情"></div>
<h2>同一身体工程曲面下的两版结构</h2><div class="compare"><img src="previews/wireless_comparison.png" alt="标准版与4G评估版CAD比较，屏幕隐藏以显示候选空间"></div><p class="small">这是实际CAD技术视图；屏幕在两图中隐藏，外观图片没有改写。橙色多为未选型预算，青色为线缆路由预算。</p>
<h2>载板位置筛查</h2><table><thead><tr><th>候选</th><th>新旧实体交叠对</th><th>内腔越界件</th><th>拆卸阻挡</th></tr></thead><tbody>GEOTABLE</tbody></table>
<p class="muted">前部方案的抽出/工具检查以已移除屏幕、面罩和屏幕框为前提。Nano SIM在取下载板后服务；模块无螺丝孔，四孔属于自定义载板。最终卡座/连接器和软套开口仍待验证。</p>
<div class="note"><strong>验证边界：</strong>43项C++网络/安全策略检查、9项BLE分片测试、15项协议检查在宿主机通过。未运行真实BLE、Security2/LESC、手机App、WSS或运营商网络。热计算中的负载、导热和通风参数是假设，不能视为实际温升预测。</div>
<h2>文件入口</h2><div class="links">LINKS</div><h2>工程决策</h2><p>V1不装4G，不新增独立Wi-Fi/蓝牙模块。优先补全真实屏幕连接器、PCM+NTC电池组与充电/电源资料，再优化内部深度及固定结构。4G是否可保持原尺寸，要以实际载板、天线、电流与热验证结果决定。</p><p class="small">BLE管理服务不作为实时语音通道；关机充电若主控断电，App应显示离线与最后状态时间。任何远程动作/参数请求都不能修改本地安全限值或解除硬件保护。</p></main></html>'''
html=html.replace('BOMCOUNT',str(len(bom['items']))).replace('SOURCECOUNT',str(len(sources))).replace('GEOTABLE',table).replace('LINKS',items)
(ROOT/'output/WIRELESS_REVIEW.html').write_text(html)
print('Wireless review entry written.')
