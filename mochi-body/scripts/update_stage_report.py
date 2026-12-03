#!/usr/bin/env python3
"""Render declared Body acceptance records; does not approve design."""
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LABELS = {'complete': '已完成', 'active': '当前主阶段', 'partial': '部分完成',
          'not_started': '未开始', 'deferred': '后续另行开展'}
GATES = {'met': '已有证据', 'open': '待完成', 'deferred': '后续实测'}


def validate(data):
    ids = {s['id'] for s in data['stages']}
    tasks = {t['id'] for t in data['backlog']}
    assert len(ids) == len(data['stages'])
    assert len(tasks) == len(data['backlog'])
    assert data['current_stage'] in ids
    for s in data['stages']:
        assert s['status'] in LABELS
        assert set(s['depends_on']) <= ids
        assert set(s['gaps']) <= tasks
        if s['status'] == 'complete':
            assert not s['gaps']
            assert all(a['state'] == 'met' for a in s['acceptance'])
        for a in s['acceptance']:
            assert a['state'] in GATES
            if a['state'] == 'met':
                assert a['evidence'], (s['id'], a['criterion'])
            for path in a['evidence']:
                # The project audit creates its own report after rendering these views.
                assert path == 'reports/project_check.json' or (ROOT / path).exists(), path
    assert set(data['next_focus']) <= tasks
    for t in data['backlog']:
        assert t['stage'] in ids
    # Stage labels alone cannot override unresolved B2 source/circuit gates.
    from audit_B2 import assert_stage_claim
    assert_stage_claim(data)


def main():
    data = json.loads((ROOT / 'config/stages.json').read_text())
    validate(data)
    standard = [s for s in data['stages'] if s['track'] == 'standard']
    counts = Counter(s['status'] for s in standard)
    tasks = {t['id']: t for t in data['backlog']}
    focus = next(s for s in data['stages'] if s['id'] == data['current_stage'])
    lines = [f"# Mochi Body 阶段看板 · {data['updated']}", '',
             f"当前主阶段：**{focus['id']} {focus['name']}**。标准版虚拟交付分为B0—B6共{len(standard)}个阶段，"
             f"已完成{counts['complete']}个，仍有{len(standard)-counts['complete']}个未验收；阶段工作量不同，不换算成完成百分比。", '',
             'B0/B1的完成指工程隔离与概念基线可检查，不等于原始六项任务已经最终验收。B7是后续专业评审/实测；X1是独立4G扩展。', '',
             '| 阶段 | 状态 | 本阶段目标 | 尚缺什么 |', '|---|---|---|---|']
    for s in data['stages']:
        missing = '；'.join(tasks[i]['title'] for i in s['gaps']) or '本阶段范围内已完成；后续设计限制继续跟踪'
        lines.append(f"| {s['id']} {s['name']} | {LABELS[s['status']]} | {s['goal']} | {missing} |")
    lines += ['', '## 下一步优先顺序', '']
    if focus.get('progress_note'):
        lines += [focus['progress_note'] + f" [本轮审查]({focus.get('progress_report','B2_selection_review.md')})。", '']
    for n, key in enumerate(data['next_focus'], 1):
        t = tasks[key]
        lines.append(f"{n}. **{key} {t['title']}**：{t['done_when']}")
    lines += ['', '## 已有证据与边界', '',
              '- CAD、STEP/STL、BOM和宿主机测试见[Body入口](../README.md)。43项C++策略检查、9个分片测试、15项协议检查是不同口径，分开报告；不包含Brain评测。',
              '- 电热报告有24组峰值预算、108组假设续航和108组集总热敏感性工况；未经校准，不能当作实测温升或安全结论。',
              '- 原始外观未扩大；机芯深度107.5mm超过90mm内部目标，12/16mm填充情景仍需整改。',
              '- Wokwi、完整ESP-IDF应用、真实BLE/手机/网络联调和毛绒外观渲染尚未完成。', '',
              '[逐阶段验收目标](../docs/ROADMAP.md) · [机器可读定义](../config/stages.json) · [职责边界](../docs/PROJECT_SCOPE.md) · [旧阶段记录](history/phase_status_P02_legacy.md)', '']
    (ROOT / 'reports/phase_status.md').write_text('\n'.join(lines))

    detail = ['# Mochi Body 阶段目标与验收', '', f"更新：{data['updated']}。来源：[stages.json](../config/stages.json)。更新阶段后运行`scripts/update_stage_report.py`生成本文和[阶段看板](../reports/phase_status.md)。", '',
              '阶段按交付及验收定义，不按文件数量或Mock运行次数计算进度。只有所有验收项有相应证据，才标为已完成；当前输入不足的阶段可先开展条件分析，依赖闭合后仍须重验。', '',
              '原始任务映射：元件调研→B1/B2；参数CAD→B1/B3；虚拟装配→B3；散热→B4；固件模拟→B5；外观渲染→B6。B0处理环境和项目组织，B7保留专业与实物验证，X1单独跟踪4G。', '',
              'B0/B1的“完成”是限定范围的概念交付完成，不把旧报告中的详细设计缺口改成通过。验收项中的链接可能是当前基线或缺口证据；待完成项有文件不代表验收通过。', '']
    for s in data['stages']:
        detail += [f"## {s['id']} {s['name']} · {LABELS[s['status']]}", '',
                   s['goal'], '', '前置验收：' + ('、'.join(s['depends_on']) or '无') + '。', '',
                   '| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |', '|---|---|---|']
        for a in s['acceptance']:
            evidence = '、'.join(f'[{p}](../{p})' for p in a['evidence']) or '尚无交付'
            detail.append(f"| {a['criterion']} | {GATES[a['state']]} | {evidence} |")
        detail.append('')
        for limitation in s.get('limitations', []):
            detail += [f'- {limitation}']
        if s.get('limitations'):
            detail.append('')
    detail += ['## 缺口清单及关闭条件', '', '| 编号 | 阶段 | 优先级 | 工作项 | 验收时如何关闭 |', '|---|---|---|---|---|']
    for t in data['backlog']:
        detail.append(f"| {t['id']} | {t['stage']} | {t['priority']} | {t['title']} | {t['done_when']} |")
    detail += ['', '当前不购买硬件。B7不属于当前纯虚拟开发的完成门槛，但在产品安全、实体使用或生产结论前必须另行完成。4G V1不装配；任何扩展约束不满足时先给出问题及候选修改方案，不能直接扩大身体。', '']
    (ROOT / 'docs/ROADMAP.md').write_text('\n'.join(detail))
    print(json.dumps({'current_stage': data['current_stage'], 'standard_virtual_stages': len(standard),
                      'complete': counts['complete'], 'remaining': len(standard)-counts['complete'],
                      'open_tasks': len(data['backlog']), 'scope': 'declared acceptance status, not safety approval'}))


if __name__ == '__main__':
    main()
