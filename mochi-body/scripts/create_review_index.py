#!/usr/bin/env python3
"""Offline review entry; original source images are linked unchanged."""
import json,zipfile
from pathlib import Path
from html import escape

root=Path(__file__).resolve().parents[1]
g=json.loads((root/'reports/geometry_check.json').read_text())
e=json.loads((root/'reports/export_verification.json').read_text())
b=json.loads((root/'research/bom.json').read_text())
links=[('统一 BOM / 厂家资料','../research/BOM.md'),('参数 JSON','../config/design.json'),('CadQuery 源码','../cad/build.py'),
       ('实体装配 STEP','cad/mochi_assembly_P01.step'),('预留空间 STEP','cad/mochi_review_volumes_P01.step'),
       ('9 个结构概念 STL','STL_concepts_P01.zip'),('干涉报告','../reports/geometry_check.md'),('电源风险','../reports/power_risks.md'),
       ('装配候选步骤','../docs/assembly_concept.md'),('阶段完成边界','../reports/phase_status.md')]
views=[('internal_isometric','内部总装'),('front','正面'),('left','侧面'),('rear','背面'),('top','顶部'),('bottom','底部'),('cutaway','剖视'),('exploded','爆炸图')]
cards=''.join(f'<a href="{u}">{escape(t)} <span>↗</span></a>' for t,u in links)
buttons=''.join(f'<button data-view="{name}" type="button">{title}</button>' for name,title in views)
rows=''.join(f'<tr><td>{escape(c["name"])}</td><td>{escape(c["manufacturer_part"])}</td><td>{escape(c["selection_status"])}</td></tr>' for c in b['items'])
page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mochi P0.1 · 工程检查</title><style>
*{box-sizing:border-box}body{margin:0;background:#f7f5ef;color:#293c35;font:15px/1.7 system-ui,-apple-system,sans-serif}main{max-width:1250px;margin:auto;padding:42px 28px}h1{font-size:38px;line-height:1.25;margin:10px 0}h2{font-size:23px;margin:40px 0 14px}.eyebrow{color:#73617a;letter-spacing:.13em;font-size:12px;font-weight:700}.note{background:#f2e4d8;border-left:4px solid #b78863;padding:17px 22px;border-radius:5px}.muted{color:#617368}section{margin-top:28px}.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:25px}.stat{background:#e9eee5;padding:18px;border-radius:12px}.stat b{display:block;font-size:29px}.links{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}.links a{display:flex;justify-content:space-between;background:white;border:1px solid #dedfd5;padding:14px 18px;border-radius:8px;color:inherit;text-decoration:none}.reference{display:grid;grid-template-columns:1fr 1fr;gap:18px}.reference img{width:100%;border-radius:12px;display:block}.viewer{background:#faf8f3;border:1px solid #e0ddd3;border-radius:16px;padding:12px}.viewer img{display:block;width:100%;max-height:790px;object-fit:contain}.buttons{display:flex;gap:7px;flex-wrap:wrap;padding:12px}button{border:1px solid #ced5cb;border-radius:20px;padding:7px 15px;background:white;color:inherit;cursor:pointer}button.active{background:#344e42;color:white}table{border-collapse:collapse;width:100%;font-size:13px;background:#fff}td,th{padding:10px 13px;text-align:left;border-bottom:1px solid #e7e5dc}th{background:#e9eee5}.scroll{overflow:auto}footer{font-size:12px;color:#6b746a;margin-top:40px}@media(max-width:720px){.stats,.links,.reference{grid-template-columns:1fr}h1{font-size:30px}main{padding:25px 17px}}
</style><main><div class="eyebrow">MOCHI / ENGINEERING REVIEW / P0.1</div><h1>麻薯，先把内部空间说清楚。</h1>
<p class="muted">环境核查 · 元件调研 · 参数化机械概念模型<br>2026-11-27 / 本地工程文件 / 不涉及硬件采购</p>
<div class="note"><strong>概念设计，尚未完成工程验证。</strong>当前尺寸有明确的来源和假设标记。固定结构、实际模块外形、线束和电源保护仍有未闭合项；热分析、Wokwi 与毛绒外观渲染尚未执行。</div>
<div class="stats"><div class="stat"><b>19</b>BOM 条目 / 15 项来源</div><div class="stat"><b>21</b>独立物理部件组</div><div class="stat"><b>9</b>结构概念 STL</div><div class="stat"><b>0</b>当前假设下静态实体交叠</div></div>
<h2>原始外观基准</h2><p class="muted">图片保持原样。以下工程投影只用于检查结构，没有代替奶油白毛绒、焦糖垂耳、薄荷蝴蝶结、黑面罩与紫色眼睛的外观要求。</p>
<div class="reference"><a href="../references/01_Original_Multiangle.png"><img src="../references/01_Original_Multiangle.png" alt="原始多角度参考"></a><a href="../references/02_Original_Six_Views_and_Expressions.png"><img src="../references/02_Original_Six_Views_and_Expressions.png" alt="原始六视图及表情参考"></a></div>
<h2>实际 CAD 结构投影</h2><div class="viewer"><div class="buttons">BUTTONS</div><img id="view" src="previews/internal_isometric.png" alt="内部总装技术预览"></div>
<p class="muted">奶油色为结构概念件，紫色为电池仓/候选电池，绿色为主控与供电代理件，橙色多为未选型模块。实体STEP不含虚拟净空体；另附检查用STEP。当前图不是最终毛绒渲染。</p>
<div class="note"><strong>8mm 填充情景下的名义几何预检：</strong>实体交叠、内腔越界、预留通道占用和天线导电物侵入均为0。<strong>12/16mm 情景存在越界，含屏幕的机芯深度也超过初始90mm目标。</strong>小间隙、公差、最大组包尺寸和柔软度仍未通过。热仿真没有温度结果。</div>
<h2>文件与报告</h2><div class="links">LINKS</div><h2>选型状态</h2><div class="scroll"><table><thead><tr><th>项目</th><th>候选/未定型号</th><th>状态</th></tr></thead><tbody>ROWS</tbody></table></div>
<footer>文件完整性：EXPORTSTATUS（只验证STEP重新导入与STL网格，不代表设计安全）。<br>先闭合PCM+NTC电池组、实际充电模块、孔位与固定结构，再推进热分析与实物评审。</footer>
<script>document.querySelectorAll('[data-view]').forEach((b,i)=>{if(!i)b.classList.add('active');b.onclick=()=>{document.getElementById('view').src='previews/'+b.dataset.view+'.png';document.getElementById('view').alt=b.textContent;document.querySelectorAll('[data-view]').forEach(x=>x.classList.toggle('active',x===b));};});</script></main></html>'''
page=page.replace('BUTTONS',buttons).replace('LINKS',cards).replace('ROWS',rows).replace('EXPORTSTATUS',e['status'])
(root/'output/REVIEW.html').write_text(page)
with zipfile.ZipFile(root/'output/STL_concepts_P01.zip','w',zipfile.ZIP_DEFLATED) as z:
    for f in sorted((root/'output/cad/print_concepts_stl').glob('*.stl')):z.write(f,f.name)
    z.writestr('READ_ME.txt','Mochi P0.1 CONCEPT ONLY. 9 structure meshes, mm. Not validated for printing, battery use or production. See reports/geometry_check.md, docs/modeling.md and reports/power_risks.md in the project.\n')
print('Offline review index and STL concept bundle written.')
