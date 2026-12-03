#!/usr/bin/env python3
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
r=json.loads((ROOT/'reports/wireless_geometry.json').read_text());w=json.loads((ROOT/'config/wireless.json').read_text())
old=json.loads((ROOT/'reports/wireless_initial_antenna_geometry.json').read_text())
selected=next(x for x in r['candidates'] if x['placement']==r['selected_for_evaluation'])
lines=['# Mochi 4G扩展可行性报告 · P0.2','',
       '**结论：保留前部载板机械候选，4G整机暂不放行。** 标准版只用ESP32-S3内置Wi-Fi/BLE，V1不安装4G。原外观基准和身体150×136×150mm工程曲面未扩大；这也没有修复P0.1含面罩机芯深度107.5mm超过初始90mm的问题。','',
       '## 证据与假设','',
       '- 原厂可核验：EC200U系列28×31×2.4mm裸模块、LCC/LGA封装、1.8V主串口和3.3–4.3V供电范围。实际地区/运营商/AT固件未选；模块本身没有安装螺孔。',
       '- 设计预算：45×44×1.6mm自定义载板，4个2.4mm孔；Nano SIM卡座、电源/电平转换/接头均为预算，未声称来自已存在的厂家板。模块周边维修空间按手册至少3mm规划，但实际PCB还需布局评审。',
       '- LTE天线型号未定。55×18×0.5mm辐射体和18×38×75mm排他体只是假设筛查体，不是厂家通用净空标准；没有S11/TRP/TIS或人体加载结果。',
       '- 关机充电保持主机/LTE断电语义；不能用App在线需求自动增加常开功耗。','',
       '原厂来源：[EC200U产品](https://www.quectel.com/product/lte-ec200u-series/)、[硬件手册V1.3](https://images.quectel.com/python/2023/04/Quectel_EC200U%E7%B3%BB%E5%88%97_%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%89%8B%E5%86%8C_V1.3.pdf)。本地PDF、校验哈希及页码见`research/source_documents/wireless`和来源W02。','',
       '## 候选位置比较','',
       '这是三种离散布局的比较，不是对全部空间的穷尽优化。结果使用P0.1电子代理件和8mm软层情景。','',
       '| 载板位置 | 新旧实体交叠对 | 内腔越界件 | ESP天线预留侵入 | 抽出阻挡 | 工具阻挡 |','|---|---:|---:|---:|---:|---:|']
for c in r['candidates']:
    lines.append(f"| {c['placement']} | {len(c['collision_pairs'])} | {len(c['outside_inner_cavity'])} | {len(c['esp32_antenna_intrusions'])} | {len(c['extraction_blockers_after_listed_removals'])} | {len(c['driver_path_blockers_after_removals'])} |")
lines+=['','前部候选位于屏幕后方，载板中心(0,-32,104)mm；49×48mm支架及模块/SIM/电源预算随载板单独建模。不是把28×31mm裸模块体积直接塞进原机芯。后部与侧部方案分别撞到舵机/电源及麦克风/功放/触摸等部件，未采用。','',
        '前部服务路径：关闭4G → 打开可拆毛绒维护区域 → 断开服务接头/同轴 → 移除屏幕、面罩和屏幕框 → 释放4个载板固定点 → 沿负Y方向抽出85mm → 在台面上访问Nano SIM。连续保守抽出包络和螺丝刀通道是在已移除上述部件后检查；完整软套开口、实际卡座锁扣、手指与连接器空间未验证。','',
        f"当前SIM卡运动预算对剩余载板/支架的阻挡数：{len(selected['sim_access_blockers_on_removed_carrier'])}。它仅是卡片运动空间，不是已确认的人机维护工艺。支架到主骨架的最终连接、螺钉长度/强度仍未设计，不能把坐标定位当作固定完成。",'',
        '## 天线与走线整改','',
        '初始左侧天线筛查体侵入麦克风/充电板区域，同轴预留撞到麦克风、功放和触摸部件。原始结果保存在`wireless_initial_antenna_geometry.json`。调整为右侧软套内天线预算和右前分段同轴路线，避免直接占用原散热竖通道。未扩大外观或把天线净空缩小来消除冲突。','',
        f"更新后前部候选：LTE假设排他体内导电件 {len(selected['lte_assumed_keepout_conductors'])} 个，同轴预算阻挡 {len(selected['coax_corridor_blockers'])} 项。",'',
        '矩形走线体不是精确线缆的弯曲扫掠，射频连接器/弯曲半径仍未选。即使以上为0，也不能认定天线有效：还需真实天线地平面、人体/电池/毛绒加载、匹配与Wi-Fi/BLE/LTE互扰测试。','',
        '## 电流、续航与散热','',
        '详见 [条件计算报告](wireless_power_thermal.md) 和机器可读JSON。已计算24组峰值供电能力预算、108组假设续航和108组集总热情景（两版本×25/30/35℃×待机/语音/关机充电×封闭/自然通风×三组参数）。',
        '', '低SOC并发负载预算存在超过当前候选PCM资料阈值范围的情景，因此不能直接复用原电池/线束/5V升压支路。独立3.8V可关闭电源、硬件温控/限流及断电高阻必须重新设计；2A与3A是不同模块能力要求，不是统一的平均电流。',
        '', '热网络输入包含未测的等效材料参数、耦合热阻、通风增益和平均耗散；结果只说明对假设高度敏感。部分情景已超出线性模型可信区间，没有把这些数值称作实际最高温度。不能给出“保持原尺寸即可安全运行4G”的结论。',
        '', '## 不扩大外观的候选修改方案','',
        '| 方案 | 目的 | 代价/下一步证据 |','|---|---|---|',
        '| V1保持Wi-Fi/BLE，4G接口/几何预算不装配 | 保持开发成本和标准版功耗 | 标准版自身的电池/充电/温升仍须完成验证 |',
        '| 屏幕改为已核验的低高度FFC连接，压缩前部层叠 | 优先解决原机芯107.5mm深度及4G维护空间 | 不能先虚构更小接头；须取得实际板型/CAD并重新做插拔、公差与线束检查 |',
        '| 合并电源与音频转接板为一块定制底板 | 释放分散板卡/排针与多余线束体积 | 增加PCB设计成本；需SI/PI/EMI、焊接和可维护性验证 |',
        '| 改善内部热耦合与隐藏低进高排路径，采用数据驱动限功耗/4G占空比 | 降低热点和平均功耗 | 充电板与电池仍隔离；不能把发热转移给电池，通风堵塞退化须测 |',
        '| 选覆盖目标频段的更小/更低功耗Cat.1 bis模块与天线 | 减少扩展约束 | 先确认地区、运营商、语音/数据业务、认证和真实弱信号功耗，不保证一定有可满足方案 |',
        '', '## 放行前门槛','',
        '精确地区SKU/运营商频段与固件 → 真实载板/天线/组包/接头 → 全部固定路径/最大装配公差 → 峰值及弱信号负载波形 → 校准热分析 → RF/共存 → 专业电池/电源/结构评审 → 实物受控温升/异常/耐久。全部闭合前，4G版保持可评审的扩展提案，不采购、不标记安全、不直接生产。']
(ROOT/'reports/4g_feasibility.md').write_text('\n'.join(lines)+'\n')
print('4G feasibility report generated from geometry checks.')
