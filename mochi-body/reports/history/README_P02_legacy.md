# Mochi 麻薯 · P0.2 无线扩展设计

当前入口：[无线扩展评审](output/WIRELESS_REVIEW.html)。已补充Wi-Fi/BLE标准版与4G虚拟评估版CAD、30条统一BOM、BLE协议、NetworkManager/本地安全策略核心，以及条件电流/续航/热敏感性分析。V1不安装4G，原外观工程曲面没有扩大。

**4G整机暂不放行。** [可行性报告](reports/4g_feasibility.md)记录几何候选与剩余门槛；[BLE接口文档](docs/BLE_interface.md)列出安全配网/绑定、状态与控制语义；[电路方案](electronics/wireless_power_plan.md)明确独立电源与电平转换。真实无线驱动、手机/加密联调、实际天线与温升验证未完成。

| P0.2交付 | 文件 |
|---|---|
| 标准版 / 4G评估装配 | [标准STEP](output/cad/wireless/mochi_wifi_ble_P02.step)、[4G STEP](output/cad/wireless/mochi_4g_expansion_eval_P02.step) |
| 机械参数与生成脚本 | [wireless.json](config/wireless.json)、[build_wireless.py](cad/build_wireless.py) |
| 通信与协议 | [固件架构](docs/wireless_architecture.md)、[GATT索引](protocol/body/GATT_index.md)、[Schema](protocol/body/command.schema.json)、[Brain桥接](docs/body_brain_bridge.md) |
| 可运行策略代码 | [Body入口](firmware/body/README.md) |
| 电流/续航/热敏感性 | [报告](reports/wireless_power_thermal.md)、[显式假设](config/wireless_analysis.json) |
| 验证与仿真任务 | [几何JSON](reports/wireless_geometry.json)、[导出验证](reports/wireless_export_verification.json)、[仿真边界](docs/wireless_simulation_plan.md) |

本轮复现（无需安装新软件）：

```sh
python3 scripts/create_wireless_catalog.py
python3 scripts/research_catalog.py
python3 scripts/create_body_protocol.py
.venv/bin/python cad/build_wireless.py
.venv/bin/python scripts/verify_wireless_outputs.py
.venv/bin/python scripts/analyze_wireless.py
python3 scripts/write_wireless_feasibility.py
python3 scripts/test_body_host.py
python3 -m unittest discover -s firmware/body/tests -p 'test_*.py' -v
mochi-brain/.venv/bin/python scripts/test_body_contract.py
.venv/bin/python cad/render_wireless.py
python3 scripts/create_wireless_review.py
```

`mochi-brain`源代码与0.1草案未更改；仅复用其现有环境中jsonschema做Body契约验证。P0.1基线参数和已交付STEP/STL保留如下，新旧版本的限制没有被掩盖。

## P0.1 机械基线记录

本轮完成环境核查、首轮元件调研、参数化机械概念模型、STEP/STL 导出及初步几何预检。**这是可检查的工程起点，不是可生产或已验证安全的设计。** 原始外观以 `references/01_Original_Multiangle.png`、`02_Original_Six_Views_and_Expressions.png` 及参考目录说明为准，未重绘毛绒风格。

先打开 [本轮检查入口](output/REVIEW.html)，或查看 [结构投影总览](output/previews/review_sheet.png)。图中为技术包络和机械代理模型，不能当作毛绒外观还原结果。

## 文件入口

| 内容 | 文件 |
|---|---|
| 环境及安装记录 | [environment.json](reports/environment.json) |
| 统一 BOM、采购/询价入口、已确认与待确认项 | [BOM.md](research/BOM.md)、[bom.json](research/bom.json) |
| 来源目录、规格书下载状态与 SHA-256 | [sources.json](research/sources.json)、[download_manifest.json](research/source_documents/download_manifest.json) |
| 所有关键尺寸、布局与状态 | [design.json](config/design.json) |
| 可编辑 CadQuery 源码 | [build.py](cad/build.py) |
| 实体装配 STEP | [mochi_assembly_P01.step](output/cad/mochi_assembly_P01.step) |
| 含半透明净空/包络的检查用 STEP | [mochi_review_volumes_P01.step](output/cad/mochi_review_volumes_P01.step) |
| 每个部件独立 STEP / 9 个结构概念 STL | [parts_step](output/cad/parts_step/)、[print_concepts_stl](output/cad/print_concepts_stl/) |
| 干涉报告及机器可读原始结果 | [geometry_check.md](reports/geometry_check.md)、[geometry_check.json](reports/geometry_check.json) |
| 调整前记录 | [baseline_geometry.md](reports/baseline_geometry.md)、[baseline_config.json](reports/baseline_config.json) |
| 导出完整性检查 | [export_verification.json](reports/export_verification.json) |
| 元件调研结论 | [research_findings.md](reports/research_findings.md) |
| 电源风险与待验证事项 | [power_risks.md](reports/power_risks.md) |
| 装配/拆卸候选步骤 | [assembly_concept.md](docs/assembly_concept.md) |
| 建模方法、假设和限制 | [modeling.md](docs/modeling.md) |
| 六阶段完成边界与后续工作 | [phase_status.md](reports/phase_status.md) |

## 复现

已获用户同意，仅安装了项目内 `.venv` 的 CadQuery 及依赖，没有安装桌面软件或修改系统 Python。使用现有 Homebrew Python 3.12；依赖实际版本见 [锁定清单](requirements-cad.lock.txt)。

```sh
.venv/bin/python scripts/check_environment.py
.venv/bin/python scripts/research_catalog.py
.venv/bin/python cad/build.py
.venv/bin/python scripts/verify_exports.py
.venv/bin/python cad/render_review.py
```

修改参数后重新生成会覆盖本轮输出。应把修改前的配置和检查报告另行保存；原始参考图不会被修改。仅运行检查可使用 `cad/build.py --checks-only`，自定义输出可指定 `--out`、`--report`。所有命令从项目根目录运行。

STEP 可以导入 FreeCAD 等工具；参数历史保存在 Python 与 JSON 中，STEP 本身不保留参数历史。本机未安装 FreeCAD，因此没有伪造 `.FCStd`。STL 是未验证的结构概念文件，不能据此直接打印后装入锂电池。

待完成的核心工作包括实际模块孔位/连接器重建、全部固定与承力路径、真实线束、温升与电源评审、Wokwi 工程和毛绒外观渲染。它们没有被本轮几何检查替代。
