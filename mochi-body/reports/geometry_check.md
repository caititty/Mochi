# P0.1 几何检查（计算生成）

状态：仅概念模型检查；不构成装配、RF、散热、电池或制造安全验证。

配置 SHA-256：`20453aaba1ceaf329ffb0b410e146e0f325f4bf2dfcfaa223e16792f7cb1ce07`。物理部件 21 组；无效形状 0 组。

## 静态实体交叠

- 本轮简化几何未检出。

## 小于 1 mm 的接触/间隙

- `{"a": "speaker", "b": "speaker_retainer", "distance_mm": 0.4}`
- `{"a": "servo", "b": "servo_cradle", "distance_mm": 0.35}`
- `{"a": "battery", "b": "battery_tray", "distance_mm": 0.0}`
- `{"a": "boost", "b": "servo_cradle", "distance_mm": 0.9}`
- `{"a": "battery_tray", "b": "battery_lid", "distance_mm": 0.0}`
- `{"a": "battery_lid", "b": "frame", "distance_mm": 0.0}`

这些接触可能是设计配合，也可能缺少公差；没有自动豁免任何正体积交叠。

## 曲面内腔检查

- 本轮简化几何未检出。

原始 112×90×110 矩形包络放入当前椭球内腔，最小化最大角点归一化平方和 q=1.935>1，不能把整个长方体当作可用空间。本轮改用圆角托盘、分散部件及局部屏幕空腔；不是对原图真实曲面的逆向测量。

含屏幕及面罩、排除独立外部USB入口的当前刚性机芯包围盒尺寸为 `[112.0, 107.5, 91.3]` mm。相对初始最大包络的偏差：

- `{"axis": "Y", "actual_mm": 107.5, "target_mm": 90}`

因此即使本轮实体无交叠，也不能称为满足原始全部包络目标。后续应压缩屏幕/排针层叠或重新安排机芯深度；本轮没有擅自把初始目标改大后宣称通过。

## 天线导电物净空

- 本轮简化几何未检出。

## 线材、通道及插头预留被占用

- 本轮简化几何未检出。

## 尾巴活动检查

按配置检查 51 个角度；下列为离散碰撞，不是连续扫掠证明。

- 本轮简化几何未检出。

## 电池向下抽出路径

仅移除底盖的连续矩形扫掠：

- `{"part": "usb", "intersection_mm3": 246.05}`
- `{"part": "battery_tray", "intersection_mm3": 16560.0}`
- `{"part": "usb_bezel", "intersection_mm3": 873.062}`

托盘底面会阻挡单独电池向下穿出，这是结构事实。调整后的候选步骤是断开外接入口的服务线、移除外部USB入口组件及机芯底盖，再将托盘和电池作为一组向下退出。该连续保守包络检查结果：

- 本轮简化几何未检出。

毛绒开口、接头脱离、托盘锁固和工具路径仍需设计，不能宣称完整可维护性已通过。外部 USB 占位件插合面相对身体底面凹入 2.50 mm；底盖上的另一开孔是内部线束通孔，两者通过待设计的服务线连接。

## 固定与约束完整性

OPEN: board clamps, bracket-to-frame attachment, servo reaction path, lid/base locking, external inlet carrier and harness retention are not complete

## 填充厚度敏感性

- `{"soft_layer_mm": 8, "outside": []}`
- `{"soft_layer_mm": 12, "outside": [{"part": "mcu", "outside_mm3": 74.08}, {"part": "mic", "outside_mm3": 26.83}, {"part": "charger", "outside_mm3": 81.67}, {"part": "boost", "outside_mm3": 2.7}, {"part": "touch", "outside_mm3": 44.73}, {"part": "battery_tray", "outside_mm3": 1357.28}, {"part": "bottom_cover", "outside_mm3": 560.97}, {"part": "frame", "outside_mm3": 413.5}, {"part": "speaker_retainer", "outside_mm3": 79.82}]}`
- `{"soft_layer_mm": 16, "outside": [{"part": "mcu", "outside_mm3": 414.74}, {"part": "mic", "outside_mm3": 121.62}, {"part": "speaker", "outside_mm3": 173.78}, {"part": "battery", "outside_mm3": 32.44}, {"part": "charger", "outside_mm3": 491.75}, {"part": "boost", "outside_mm3": 55.04}, {"part": "touch", "outside_mm3": 170.13}, {"part": "battery_tray", "outside_mm3": 5802.71}, {"part": "battery_lid", "outside_mm3": 418.33}, {"part": "bottom_cover", "outside_mm3": 1974.06}, {"part": "frame", "outside_mm3": 1850.96}, {"part": "speaker_retainer", "outside_mm3": 188.05}]}`

## 检查边界

- `"Proxy dimensions and incomplete mounting features prevent production validation."`
- `"Near pairs are not tolerance stack checks. Header positions and cable dimensions remain assumptions."`
- `"RF check is conductive-object geometry only; dielectrics, body loading and throughput untested."`
- `"Tail test is a discrete 1-degree rigid-link check; shaft, horn, soft tail and harness not validated."`
- `"Battery extraction prism excludes disconnected leads and flexible textiles; real sequence requires unplugging and freeing the tray."`
- `"No thermal/CFD/FEA, impact, fatigue, pinch force, battery abuse or electrical certification was performed."`
