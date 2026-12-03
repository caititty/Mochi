# B3详细结构承力、拆装工具空间与线束弯曲验证 · B3-MD1 · 2026-11-30

**B3-MD1 在 B3-CD1（深度 90.00 mm、8/12 mm 填充零突出）基础上补齐了避开电芯软包的 4×M2 外部锁固螺柱、舵机反力加强筋、Pololu #2891 实测孔位安装柱、主控导轨、Ø6 mm 螺丝刀拆装路径及 5 组线束弯曲半径审计，并导出装配 STEP 与 9 个概念打印件 STL。**

三维总检 **13/13 通过**：包络 `106.04 × 89.639 × 84.969 mm`（≤ 112 × 90 × 110 mm），0 布尔交叠，0 天线侵入，8 mm 与 12 mm 填充均 0 突出，4 处 M2 螺柱 100% 位于 LP954896 软包投影外，0 处螺丝刀路径遮挡。

## 新增承力与可维护性特征

1. **防刺穿外部 M2 锁固柱（M04 红线闭合）**：4 组 M2 螺钉孔由原中心区域移至 `Y = -29.0 / +23.0 mm, X = ±28.0 mm`，完全位于 LP954896 电芯（`Y = -26.75 .. +21.75 mm`）外部，杜绝装配螺钉误入锂电池软包风险；Ø6 mm 螺丝刀轴由底面 `-Z` 直达全部 4 颗螺钉零遮挡。
2. **舵机反力传力筋**：在 `servo_cradle` 两侧下方新增 2.2 mm 厚垂直反力筋（`X = -7.0 / +18.4 mm`），直接与主架 `frame` 刚性融合，将 ±25° 尾巴摆动反力矩导入骨架。
3. **Pololu #2891 实测孔位安装柱与主控导轨**：按 B2 交叉核对的 Pololu DXF/STEP 孔距（`±18.16, ∓5.46 mm`）在主架上生成 2 颗 Ø4.4 mm / M2 安装柱；主控开槽两侧增加 4 mm 高导向卡轨。
4. **线束弯曲半径审计**：电池 3 线、屏幕排线、舵机 3 线及右置短距功放-喇叭对绞线均满足 6×OD 弯曲空间；底部 USB-C 维护引线（`OD ≈ 3.5 mm`）显式标注需采用高柔硅胶线与可插拔中继接头以支持托盘向下拆出。

## 13 项自动三维检查

| 检查项 | 结论 |
|---|---|
| outer plush datum unchanged (150x136x150 mm) | 通过 |
| all CAD shapes valid after adding bosses/gussets/standoffs | 通过 |
| core depth <= 90.0 mm target preserved | 通过 |
| core width <= 112.0 mm & height <= 110.0 mm preserved | 通过 |
| zero static 3D Boolean overlaps | 通过 |
| zero protrusions outside 8mm and 12mm soft-layer cavities | 通过 |
| zero conductive intrusions into 15mm ESP32-S3 antenna keepout | 通过 |
| zero blocked wire/vent/USB corridors | 通过 |
| zero tail linkage collisions across -25..+25 deg | 通过 |
| zero tray+battery downward extraction blockers | 通过 |
| all 4 M2 fastener bosses strictly outside LP954896 pouch footprint (M04 safety) | 通过 |
| zero M2 screwdriver tool-access obstructions (Ø6mm from -Z) | 通过 |
| STEP re-import valid & all 9 printable concept STLs exported | 通过 |

## 导出文件与复现

- [B3-MD1 装配 STEP](../output/cad/core_depth_B3_MD1/mochi_core_B3_MD1.step)（133 个实体，SHA256 已校验）
- 9 个概念打印件 STL 位于 [output/cad/core_depth_B3_MD1/stl/](../output/cad/core_depth_B3_MD1/stl/)
- [检查 JSON与线束/螺柱审计](mechanical_detail_B3/checks.json) · [上游 B3-CD1 六视图评审](B3_core_depth_review.md)

```sh
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_mechanical_detail_B3.py
```

## 尚未闭合项

- Board clamps for unverified modules (INMP441 breakout, PS1 final routed PCB, ER-TFTM024IPS-3 exact hole pattern) remain pending B2 closure.
- USB service lead 21mm bundle bend radius requires flexible silicone wire + detachable service connector verification in physical build.
- 3D-printed material flame-retardancy (UL94 V-0/PETG/ABS), heat-set insert pullout torque, and drop durability remain B7 physical tests.
